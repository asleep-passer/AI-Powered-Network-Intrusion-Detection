"""Compare feature sets on identical training folds, separate from final testing."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import confusion_matrix, f1_score
from sklearn.model_selection import StratifiedKFold

from prepare_data import load_valid
from schema import FEATURES, FLOW_FEATURES, LABEL, PORT, SEED, WINDOW

HEADER = "Fwd Header Length"
BACK = "Init_Win_bytes_backward"
ALTERNATIVE = (*FLOW_FEATURES, HEADER, WINDOW, BACK)


def save_text(path, lines):
    text = "\n".join(lines) + "\n"
    path.write_text(text, encoding="utf-8")
    print(text, end="")


def check(source, output):
    clean, labels = load_valid(source, extra=(HEADER, BACK))
    conflicts = [
        "Feature combinations | Rows with identical inputs and both labels",
        f"{len(labels):,} source rows  |  {len(labels) - len(clean):,} invalid  |  {len(clean):,} valid",
        "",
        f"{'Inputs':<9}{'Added to the 12 flow features':<50}{'Conflicting rows':>17}",
    ]
    for extra in [(), (PORT,), (WINDOW,), (PORT, WINDOW), (HEADER, WINDOW, BACK)]:
        columns = [*FLOW_FEATURES, *extra]
        mixed = clean.groupby(columns, sort=False, dropna=False)[LABEL].transform("nunique").gt(1)
        name = " + ".join(extra) or "None"
        if len(extra) == 3:
            name = "Fwd Header Length + both Init_Win_bytes fields"
        conflicts.append(f"{len(columns):<9}{name:<50}{int(mixed.sum()):>17,}")
    save_text(output / "conflicts.txt", conflicts)

    # 按清洗时保留的首条记录补齐对照特征。只用 14 个输入字段匹配，避免把答案 Label 带入匹配条件。
    train = pd.read_csv(output / "train.csv", float_precision="round_trip")
    keys = list(FEATURES)
    lookup = clean.drop_duplicates(subset=keys)[[*keys, HEADER, BACK]]
    train = train.merge(lookup, on=keys, how="left", validate="one_to_one", sort=False)
    if train[[HEADER, BACK]].isna().any().any():
        raise ValueError("Could not match training records. Re-run prepare_data.py with this CSV.")
    y = train[LABEL]
    split = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)
    folds = list(split.split(train[keys], y))
    # 只把 12,000 条训练记录分成五份，3,000 条测试记录留到最后评分。
    # 分层让各份的攻击比例接近。固定种子 252，三组特征共用同一套划分，便于公平比较。
    settings = f"{len(folds[0][0]):,} train  |  {len(folds[0][1]):,} validate  |  100 trees  |  Seed {SEED}"
    detailed = [
        f"Five-fold validation | {len(train):,} training rows",
        settings, "",
        "Inputs    Fold 1    Fold 2    Fold 3    Fold 4    Fold 5    Mean F1   SD (pp)",
    ]
    summary = [
        "Training set | Stratified five-fold validation",
        settings, "",
        "Inputs   Mean F1   SD (pp)   False alarms   Missed attacks",
    ]
    records = []
    # 12 项是基础流量特征。正式的 14 项加了目的端口和正向初始窗口。
    # 15 项方案从基础 12 项出发，加入正向包头长度和双向初始窗口。
    for columns in (FLOW_FEATURES, FEATURES, ALTERNATIVE):
        X = train[list(columns)]
        scores, false_alarms, misses = [], 0, 0
        # 每轮用 a 的 9,600 条记录重新训练，用 b 的 2,400 条记录验证。每条记录只验证一次。
        for i, (a, b) in enumerate(folds, 1):
            forest = RandomForestClassifier(n_estimators=100, random_state=SEED, n_jobs=-1)
            forest.fit(X.iloc[a], y.iloc[a])
            pred = forest.predict(X.iloc[b])
            # 把攻击（1）当作正类。正常流量占绝大多数，只看准确率容易忽略漏报。
            f1 = f1_score(y.iloc[b], pred, pos_label=1)
            tn, fp, fn, tp = confusion_matrix(y.iloc[b], pred, labels=[0, 1]).ravel()
            records.append((len(columns), i, tn, fp, fn, tp, f1))
            scores.append(f1 * 100)
            false_alarms += fp
            misses += fn
        # 五折的 F1 取平均值，标准差反映各折的波动。误报和漏报分别累计五折的条数。
        mean, spread = np.mean(scores), np.std(scores)
        fold_scores = "".join(f"{s:9.4f}%" for s in scores)
        detailed.append(f"{len(columns):<6}{fold_scores}{mean:10.4f}%{spread:10.4f}")
        summary.append(f"{len(columns):<6}{mean:10.4f}%{spread:10.4f}{false_alarms:15d}{misses:17d}")
    save_text(output / "fivefold.txt", detailed)
    save_text(output / "fivefold-summary.txt", summary)
    fields = ["inputs", "fold", "tn", "fp", "fn", "tp", "attack_f1"]
    pd.DataFrame(records, columns=fields).to_csv(output / "folds.csv", index=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", type=Path, default=Path("artifacts"))
    args = parser.parse_args()
    check(args.source, args.output)
