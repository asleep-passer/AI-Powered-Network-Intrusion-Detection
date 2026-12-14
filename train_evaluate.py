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
    predictions = model.predict(features)  # Use true labels only for scoring.
    has_alerts = bool((predictions == 1).any())  # With no alerts, precision is undefined (JSON null).
    return {
        "accuracy": accuracy_score(labels, predictions),
        "precision": precision_score(labels, predictions, pos_label=1, zero_division=0) if has_alerts else None,
        "recall": recall_score(labels, predictions, pos_label=1),
        "f1": f1_score(labels, predictions, pos_label=1),
    }, confusion_matrix(labels, predictions, labels=[0, 1]).tolist()  # Rows are actual classes, columns are predictions.


def train_and_save(output):
    train = pd.read_csv(output / "train.csv", float_precision="round_trip")
    test = pd.read_csv(output / "test.csv", float_precision="round_trip")
    for split in (train, test):
        if set(split[LABEL]) != {0, 1}:
            raise ValueError("Both data splits must contain both classes.")
    columns = list(FEATURES)
    train_features, train_labels = train[columns], train[LABEL]
    test_features, test_labels = test[columns], test[LABEL]
    
    # Both models use the same test rows. The baseline always predicts the most common training class.
    baseline = DummyClassifier(strategy="most_frequent")
    forest = RandomForestClassifier(n_estimators=100, random_state=SEED, n_jobs=-1)
    results = {}
    for key, model in (("majority_baseline", baseline), ("random_forest", forest)):
        model.fit(train_features, train_labels)
        scores, matrix = evaluate(model, test_features, test_labels)
        results[key] = {"scores": scores, "confusion_matrix": matrix}
    
    # Keep both predictions beside the true label for the Excel matrix checks.
    rows = pd.DataFrame({  
        "test_record": range(1, len(test) + 1),
        "csv_line": range(2, len(test) + 2),  # The header puts test record 1 on line 2.
        "actual": test_labels,
        "baseline_pred": baseline.predict(test_features),
        "forest_pred": forest.predict(test_features),
    })
    rows.to_csv(output / "predictions.csv", index=False)
    for name in ("baseline", "forest"):
        missed = rows["actual"].eq(1) & rows[name + "_pred"].eq(0)  # An attack (1) predicted as normal (0).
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
