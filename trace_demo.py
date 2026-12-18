"""Trace the worked example in slides 6 and 7 using the saved forest."""

from pathlib import Path

import joblib
import numpy as np

from app import read_demo_file
from schema import FEATURES

ROOT = Path(__file__).resolve().parent


def main():
    forest = joblib.load(ROOT / "artifacts" / "random_forest.joblib")
    if tuple(forest.feature_names_in_) != FEATURES:
        raise ValueError("Rebuild the saved forest with train_evaluate.py.")
    record, tree_number = 2, 32  # Both numbers start at 1.
    frame = read_demo_file(ROOT / "demo.csv").iloc[[record - 1]]
    row = frame.to_numpy()
    tree = forest.estimators_[tree_number - 1]
    nodes = tree.tree_
    path = tree.decision_path(row).indices
    lines = [f"demo.csv    Record {record}    Tree {tree_number}"]
    # The next node in the path tells us which branch the record took.
    for node, child in zip(path, path[1:]):
        feature = nodes.feature[node]
        value = row[0, feature]
        left = child == nodes.children_left[node]
        op, side = ("<=", "left") if left else (">", "right")
        lines.append(f"Node {node}   {FEATURES[feature]}")
        lines.append(f"  {value:g} {op} {nodes.threshold[node]:g}   {side} to {child}")
    probabilities = tree.predict_proba(row)[0]
    lines.append(f"Leaf {path[-1]}   P(normal)={probabilities[0]:.2f}   P(attack)={probabilities[1]:.2f}")
    # The forest averages class probabilities. The vote counts below are for display only.
    votes = np.array([t.predict_proba(row)[0] for t in forest.estimators_])
    means = votes.mean(axis=0)
    scores = forest.predict_proba(frame)[0]
    np.testing.assert_allclose(means, scores)
    y = int(forest.predict(frame)[0])
    normal = int(np.sum(votes[:, 0] > votes[:, 1]))
    attack = int(np.sum(votes[:, 1] > votes[:, 0]))
    lines += [
        "",
        f"demo.csv    Record {record}    Random forest",
        f"Trees: {len(votes)}    Inputs: {forest.n_features_in_}    max_features: {tree.max_features_}",
        f"Favour attack: {attack}    Normal: {normal}    Ties: {len(votes)-attack-normal}",
        "                   Normal    Attack",
        f"Mean across trees  {means[0]:.6f}  {means[1]:.6f}",
        f"predict_proba      {scores[0]:.6f}  {scores[1]:.6f}",
        f"predict            {y} ({'attack' if y else 'normal'})",
    ]
    output = "\n".join(lines) + "\n"
    (ROOT / "artifacts" / "demo_trace.txt").write_text(output, encoding="utf-8")
    print(output, end="")


if __name__ == "__main__":
    main()
