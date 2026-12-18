"""Classify prerecorded flows from a fixed demo or a CSV opened on this computer."""

import argparse
import csv
import io
import json
from itertools import islice
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from flask import Flask, Response, render_template, request

from schema import FEATURES, invalid_cells

PROJECT = Path(__file__).resolve().parent
DEMO_ROW_LIMIT = 100
IMPORT_ROW_LIMIT = 500_000
IMPORT_MIB = 160
BATCH_SIZE = 10_000


class DemoInputError(ValueError):
    """The selected CSV does not match the model input format."""


class InvalidNumber(DemoInputError):
    """Only invalid numeric rows can be skipped with explicit consent."""


class PredictionError(ValueError):
    """The model did not return one binary prediction per record."""


def read_batches(stream, *, demo=False, skip_invalid=False):
    """Keep source row indices and discard all non-feature fields before prediction."""
    reader = csv.reader(stream, strict=True)
    header = [name.strip() for name in next(reader, [])]
    if not header:
        raise DemoInputError("The CSV is empty.")
    missing = [name for name in FEATURES if name not in header]
    if missing:
        raise DemoInputError("Missing columns: " + ", ".join(missing))
    duplicates = [name for name in FEATURES if header.count(name) > 1]
    if duplicates:
        raise DemoInputError("Duplicate columns: " + ", ".join(duplicates))
    # Only the fixed demo forbids extra columns. Imports may contain labels.
    extra = len(header) - len(FEATURES)
    if demo and extra:
        raise DemoInputError("Unexpected columns: " + ", ".join(sorted(set(header) - set(FEATURES))))
    positions = [header.index(name) for name in FEATURES]
    limit = DEMO_ROW_LIMIT if demo else IMPORT_ROW_LIMIT

    def feature_rows():
        for number, row in enumerate(reader, 1):
            if number > limit:
                raise DemoInputError(f"Use a CSV with at most {limit:,} records.")
            if len(row) != len(header):
                raise DemoInputError(f"Record {number} has the wrong number of values.")
            yield [row[pos] for pos in positions]

    rows = feature_rows()
    offset = 0
    while batch := list(islice(rows, BATCH_SIZE)):
        # Preserve CSV record numbers across batches and skipped rows.
        frame = pd.DataFrame(batch, columns=FEATURES, index=range(offset, offset + len(batch)))
        numbers = frame.apply(pd.to_numeric, errors="coerce")
        # The forest converts its inputs to float32 internally.
        bad = invalid_cells(numbers) | (numbers.to_numpy() > np.finfo(np.float32).max)
        rejected = bad.any(axis=1)
        if rejected.any() and not skip_invalid:
            row, col = np.argwhere(bad)[0]
            raise InvalidNumber(f"Invalid value in record {offset + row + 1}, column {FEATURES[col]}.")
        yield numbers.loc[~rejected], int(rejected.sum()), extra
        offset += len(batch)
    if not offset:
        raise DemoInputError("The CSV has no records.")


def read_demo_file(path):
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            # The demo limit is smaller than one batch.
            return next(read_batches(stream, demo=True))[0]
    except (OSError, UnicodeError, csv.Error) as error:
        raise DemoInputError("The demo file could not be read as UTF-8 CSV.") from error


def classify(model, frame):
    predictions = np.asarray(model.predict(frame))
    if predictions.shape != (len(frame),) or not np.isin(predictions, [0, 1]).all():
        raise PredictionError("The model returned invalid predictions.")
    return [(index + 1, int(label), *values)
            for (index, *values), label in zip(frame.itertuples(name=None), predictions)]


def analyze_csv(stream, model, skip_invalid):
    # Encode each batch before loading the next one.
    output = io.BytesIO()
    output.write(b'{"rows":[')
    skipped = 0
    has_rows = False
    for frame, rejected, extra in read_batches(stream, skip_invalid=skip_invalid):
        skipped += rejected
        if frame.empty:
            continue
        if has_rows:
            output.write(b",")
        records = classify(model, frame)
        output.write(json.dumps(records, separators=(",", ":"), allow_nan=False)[1:-1].encode())
        has_rows = True
    if not has_rows:
        raise DemoInputError("No valid records remain. Check the numeric feature values.")
    output.write(f'],"skipped":{skipped},"extra":{extra}}}'.encode())
    return Response(output.getvalue(), mimetype="application/json")


def create_app(demo_path, model):
    app = Flask(__name__)
    app.config.update(MAX_CONTENT_LENGTH=IMPORT_MIB * 1024**2, TRUSTED_HOSTS=["localhost", "127.0.0.1"])

    @app.after_request
    def local_only(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
        )
        return response

    @app.get("/")
    def dashboard():
        rows, error, status = [], None, 200
        try:
            rows = classify(model, read_demo_file(demo_path))
        except DemoInputError as exc:
            error, status = str(exc), 422
        except PredictionError as exc:
            error, status = str(exc), 500
        attacks = sum(row[1] for row in rows)
        return render_template(
            "dashboard.html", source=demo_path.name, features=FEATURES, rows=rows, error=error,
            total=len(rows), normal=len(rows) - attacks, attack=attacks,
            max_mib=IMPORT_MIB, max_rows=IMPORT_ROW_LIMIT,
        ), status

    @app.errorhandler(413)
    def too_large(_exc):
        return {"error": f"Choose a CSV up to {IMPORT_MIB} MiB."}, 413

    @app.post("/analyze")
    def analyze():
        # The dashboard sets this header on same-origin CSV requests.
        if (request.remote_addr != "127.0.0.1" or request.headers.get("X-Local-Import") != "1"
                or (request.origin and request.origin != request.host_url.rstrip("/"))):
            return {"error": "Open the dashboard on this computer to import a CSV."}, 403
        if request.mimetype != "text/csv":
            return {"error": "Choose a UTF-8 CSV file."}, 415
        try:
            with io.TextIOWrapper(io.BufferedReader(request.stream), encoding="utf-8-sig", newline="") as stream:
                return analyze_csv(stream, model, request.args.get("skip_invalid") == "1")
        except InvalidNumber as exc:
            return {"error": str(exc), "canSkip": True}, 422
        except DemoInputError as exc:
            return {"error": str(exc)}, 422
        except (csv.Error, UnicodeError):
            return {"error": "Could not parse the file. Use a comma-separated UTF-8 CSV."}, 422
        except PredictionError as exc:
            return {"error": str(exc)}, 500

    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", type=Path, default=PROJECT / "demo.csv")
    parser.add_argument("--model", type=Path, default=PROJECT / "artifacts" / "random_forest.joblib")
    parser.add_argument("--port", type=int, default=5052)
    parser.add_argument("--open-browser", action="store_true", help="Open the local dashboard in the default browser.")
    args = parser.parse_args()
    if not args.model.is_file():
        parser.exit(2, "Model file missing. Run prepare_data.py and train_evaluate.py first.\n")
    app = create_app(args.demo, joblib.load(args.model))
    if args.open_browser:
        import webbrowser
        from http.client import HTTPConnection
        from werkzeug.serving import make_server

        url = f"http://127.0.0.1:{args.port}/"
        # Reuse an existing FlowLens instance on a second launch.
        connection = HTTPConnection("127.0.0.1", args.port, timeout=2)
        try:
            connection.request("GET", "/")
            if b"<title>FlowLens" in connection.getresponse().read(1024):
                webbrowser.open(url)
                raise SystemExit(0)
            parser.exit(1, "Port in use. Choose a different port with --port.\n")
        except (ConnectionRefusedError, TimeoutError):
            pass
        finally:
            connection.close()
        with make_server("127.0.0.1", args.port, app, threaded=True) as server:
            print(f"Open {url} in your browser. Press Ctrl+C to stop.")
            webbrowser.open(url)
            server.serve_forever()
    else:
        app.run(host="127.0.0.1", port=args.port, debug=False)
