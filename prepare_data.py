"""Prepare a repeatable binary-classification subset of the course Tuesday CSV."""

import argparse
import csv
import json
from pathlib import Path

import pandas as pd
from sklearn.model_selection import train_test_split

from schema import FEATURES, LABEL, RAW_LABELS, SEED, invalid_cells


def class_counts(labels):
    return {str(label): int(count) for label, count in labels.value_counts().sort_index().items()}


def load_valid(source, extra=()):
    """Apply the official 14-field filter, optionally retaining comparison columns."""
    # Ignore a UTF-8 BOM and trim header whitespace before checking for duplicate names.
    with source.open(encoding="utf-8-sig", newline="") as stream:
        headers = [name.strip() for name in next(csv.reader(stream))]
    required = [*FEATURES, LABEL, *extra]
    if any(headers.count(column) != 1 for column in [*FEATURES, LABEL]):
        raise ValueError("The course CSV must contain each required column exactly once.")
    if any(column not in headers for column in extra):
        raise ValueError("Missing comparison column in the course CSV.")

    # Take the first Fwd Header Length in the optional comparison (two copies).
    selected_positions = [headers.index(column) for column in required]
    selected_set = set(selected_positions)
    raw = pd.read_csv(source, encoding="utf-8-sig", usecols=selected_set)
    # pandas returns selected columns in file order, even when usecols is a set.
    raw.columns = [headers[position] for position in sorted(selected_positions)]
    raw_labels = raw[LABEL].astype("string").str.strip()
    # Turn malformed numbers into NaN so the shared validator can flag them.
    values = raw.loc[:, list(FEATURES)].apply(pd.to_numeric, errors="coerce")
    # Map both attack types to 1 and BENIGN to 0. Unknown labels remain missing.
    labels = raw_labels.map(RAW_LABELS)
    # Reject the entire row if any of the 14 inputs is invalid or the label is missing.
    valid = ~invalid_cells(values).any(axis=1) & labels.notna()
    clean = values.loc[valid].assign(Label=labels.loc[valid].astype("int8"))
    # Keep comparison fields aligned by source index without using them to filter rows.
    for name in extra:
        clean[name] = raw.loc[valid, name]
    return clean, raw_labels


def prepare(source, output, demo_path):
    clean, raw_labels = load_valid(source)

    # Keep contradictory feature duplicates out of both train and test.
    # Mark every row in a group when the same inputs have both binary labels.
    conflicting = clean.groupby(list(FEATURES), sort=False)[LABEL].transform("nunique").gt(1)
    consistent = clean.loc[~conflicting]
    # Keep the first consistent copy before splitting to prevent overlap between sets.
    unique = consistent.drop_duplicates(subset=list(FEATURES))
    if unique[LABEL].value_counts().reindex([0, 1], fill_value=0).min() < 20:
        raise ValueError("Not enough distinct valid records per class for a separate demo and split.")

    # Reserve 16 distinct flows per class before sampling the training and test data.
    demo_parts = [
        unique.loc[unique[LABEL].eq(label)].sample(n=16, random_state=SEED)
        for label in (0, 1)
    ]
    demo = pd.concat(demo_parts).sample(frac=1, random_state=SEED)
    remaining = unique.drop(index=demo.index)
    # Stratify both splits to preserve the attack proportion in the remaining data.
    project, _ = train_test_split(
        remaining, train_size=15_000, random_state=SEED, stratify=remaining[LABEL]
    )
    train, test = train_test_split(
        project, test_size=0.2, random_state=SEED, stratify=project[LABEL]
    )

    output.mkdir(parents=True, exist_ok=True)
    train.to_csv(output / "train.csv", index=False, float_format="%.17g")
    test.to_csv(output / "test.csv", index=False, float_format="%.17g")
    demo.loc[:, list(FEATURES)].to_csv(demo_path, index=False, float_format="%.17g")
    demo_labels = pd.DataFrame({
        "Record number": range(1, len(demo) + 1),
        LABEL: demo[LABEL],
        "Original label": raw_labels.loc[demo.index],
    })
    demo_labels.to_csv(demo_path.with_name(f"{demo_path.stem}_labels.csv"), index=False)
    summary = {
        "source_file": source.name,
        "source_rows": len(raw_labels),
        "source_class_counts": class_counts(raw_labels.fillna("<missing>")),
        "valid_rows_before_deduplication": len(clean),
        "invalid_rows_removed": len(raw_labels) - len(clean),
        "conflicting_rows_removed": int(conflicting.sum()),
        "duplicate_rows_removed": len(consistent) - len(unique),
        "clean_rows": len(unique),
        "clean_class_counts": class_counts(unique[LABEL]),
        "project_class_counts": class_counts(project[LABEL]),
        "train_class_counts": class_counts(train[LABEL]),
        "test_class_counts": class_counts(test[LABEL]),
        "demo_rows": len(demo),
        "random_seed": SEED,
        "features": FEATURES,
    }
    (output / "data_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", type=Path, default=Path("artifacts"))
    parser.add_argument("--demo", type=Path, default=Path("demo.csv"))
    args = parser.parse_args()
    prepare(args.source, args.output, args.demo)
