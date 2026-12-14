"""Train the majority baseline and a Random Forest; compare on the same holdout."""

import argparse
import json
from pathlib import Path

import joblib
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score

from schema import FEATURES, LABEL, SEED


def evaluate(model, features, labels):
    predictions = model.predict(features)  # 只给模型输入特征，真实标签用于给预测打分。
    has_alerts = bool((predictions == 1).any())  # 没有告警时，精确率的分母为零，写入 JSON 时记为 null。
    return {
        "accuracy": accuracy_score(labels, predictions),
        "precision": precision_score(labels, predictions, pos_label=1, zero_division=0) if has_alerts else None,
        "recall": recall_score(labels, predictions, pos_label=1),
        "f1": f1_score(labels, predictions, pos_label=1),
    }, confusion_matrix(labels, predictions, labels=[0, 1]).tolist()  # 行是真实类别，列是预测类别，0 正常、1 攻击。


def train_and_save(output):
    train = pd.read_csv(output / "train.csv", float_precision="round_trip")
    test = pd.read_csv(output / "test.csv", float_precision="round_trip")
    for split in (train, test):
        if set(split[LABEL]) != {0, 1}:
            raise ValueError("Both data splits must contain both classes.")
    columns = list(FEATURES)
    train_features, train_labels = train[columns], train[LABEL]
    test_features, test_labels = test[columns], test[LABEL]
    # 两个模型用同一批测试记录评分。基线总猜训练集中最多的类别，本次是正常流量。
    baseline = DummyClassifier(strategy="most_frequent")
    forest = RandomForestClassifier(n_estimators=100, random_state=SEED, n_jobs=-1)
    results = {}
    for key, model in (("majority_baseline", baseline), ("random_forest", forest)):
        model.fit(train_features, train_labels)
        scores, matrix = evaluate(model, test_features, test_labels)
        results[key] = {"scores": scores, "confusion_matrix": matrix}
    rows = pd.DataFrame({  # 每行并列保存真实标签和两个预测，便于用 Excel 复核混淆矩阵。
        "test_record": range(1, len(test) + 1),
        "csv_line": range(2, len(test) + 2),  # 首行是表头，测试记录 1 对应 CSV 第 2 行。
        "actual": test_labels,
        "baseline_pred": baseline.predict(test_features),
        "forest_pred": forest.predict(test_features),
    })
    rows.to_csv(output / "predictions.csv", index=False)
    for name in ("baseline", "forest"):
        missed = rows["actual"].eq(1) & rows[name + "_pred"].eq(0)  # 漏报：真实为攻击，模型判为正常。
        rows.loc[missed].to_csv(output / f"{name}_misses.csv", index=False)
    report = {
        "feature_count": len(columns),
        "positive_class": 1,
        "confusion_matrix_order": "rows actual [0, 1]; columns predicted [0, 1]",
        "precision_null_means": "No positive predictions",
        "test_rows": len(test),
        "models": results,
    }
    joblib.dump(forest, output / "random_forest.joblib", compress=3)
    (output / "metrics.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("artifacts"))
    args = parser.parse_args()
    train_and_save(args.output)
