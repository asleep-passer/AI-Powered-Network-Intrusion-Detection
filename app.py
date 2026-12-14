"""Run a read-only local dashboard against one configured small CSV."""

import argparse
import csv
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from flask import Flask, render_template

from schema import FEATURES, invalid_cells

# Project root directory, used to locate the default demo data and model files.
PROJECT = Path(__file__).resolve().parent
# Maximum number of records allowed in the demo CSV, to avoid loading an oversized file at once.
DEMO_ROW_LIMIT = 100
# Maximum number of attack alerts displayed on the dashboard.
ALERT_DISPLAY_LIMIT = 20


class DemoInputError(ValueError):
    """A local demo file could not be used."""
    # Custom exception raised when a local demo data file cannot be read correctly.


def read_demo_file(path):
    """Read and validate the local demo CSV and return a numeric feature DataFrame."""
    rows = []
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.reader(stream, strict=True)
            # Read the header and strip leading/trailing whitespace from each column name.
            header = [name.strip() for name in next(reader, [])]
            if not header:
                raise DemoInputError("The demo CSV is empty.")
            # Duplicate column names in the header are not allowed.
            if len(set(header)) != len(header):
                raise DemoInputError("The demo CSV has duplicate column names.")
            # Verify that the CSV columns exactly match the features required by the model
            # (neither missing nor extra columns are allowed).
            required = set(FEATURES)
            missing = required.difference(header)
            if missing:
                raise DemoInputError("Missing columns: " + ", ".join(sorted(missing)))
            extra = set(header).difference(required)
            if extra:
                raise DemoInputError("Unexpected columns: " + ", ".join(sorted(extra)))

            for record_number, row in enumerate(reader, start=1):
                # The number of records must not exceed the limit.
                if record_number > DEMO_ROW_LIMIT:
                    raise DemoInputError(f"Use a demo file with at most {DEMO_ROW_LIMIT} records.")
                # Each row must have the same number of fields as the header.
                if len(row) != len(header):
                    raise DemoInputError(f"Record {record_number} has the wrong number of values.")
                rows.append(row)
    except (OSError, UnicodeError, csv.Error) as error:
        raise DemoInputError("The demo file could not be read as UTF-8 CSV.") from error

    if not rows:
        raise DemoInputError("The demo CSV has no records.")
    # Select columns in the feature order defined by FEATURES and coerce them to numeric values
    # (values that cannot be converted are set to NaN).
    frame = pd.DataFrame(rows, columns=header).loc[:, list(FEATURES)]
    numeric = frame.apply(pd.to_numeric, errors="coerce")
    bad_values = invalid_cells(numeric)
    if bad_values.any():
        row, column = np.argwhere(bad_values)[0]
        raise DemoInputError(f"Invalid value in record {row + 1}, column {FEATURES[column]}.")
    return numeric


def create_app(demo_path, model):
    """Create the Flask application providing a read-only intrusion-detection dashboard."""
    app = Flask(__name__)

    @app.get("/")
    def dashboard():
        # Read and validate the demo data; return 422 with an error message on failure.
        try:
            features = read_demo_file(demo_path)
        except DemoInputError as error:
            return render_template("dashboard.html", error=str(error), source=demo_path.name), 422

        # Use the model to predict each record (0 = normal, 1 = attack).
        predictions = np.asarray(model.predict(features))
        # Validate the shape and values of the predictions; return 500 if invalid.
        if predictions.shape != (len(features),) or not np.isin(predictions, [0, 1]).all():
            return render_template(
                "dashboard.html", error="The model returned invalid predictions.", source=demo_path.name
            ), 500
        # Extract the record indices predicted as attacks (1-based).
        alerts = np.flatnonzero(predictions == 1) + 1
        return render_template(
            "dashboard.html",
            source=demo_path.name,
            feature_count=len(FEATURES),
            total=len(features),
            normal=len(features) - len(alerts),
            attack=len(alerts),
            alerts=alerts[:ALERT_DISPLAY_LIMIT].tolist(),
        )

    return app


if __name__ == "__main__":
    # Define command-line arguments: demo data path, model path, and server port.
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", type=Path, default=PROJECT / "demo.csv")
    parser.add_argument("--model", type=Path, default=PROJECT / "artifacts" / "random_forest.joblib")
    parser.add_argument("--port", type=int, default=5052)
    args = parser.parse_args()
    # Exit with an error if the model file does not exist.
    if not args.model.is_file():
        parser.exit(2, "Model file missing. Run prepare_data.py and train_evaluate.py first.\n")
    model = joblib.load(args.model)
    # Start the service locally read-only with debug mode disabled.
    create_app(args.demo, model).run(host="127.0.0.1", port=args.port, debug=False)
