"""Required dashboard and prediction checks (run with python -m unittest -v)."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import joblib
import numpy as np
import pandas as pd

from app import PROJECT, create_app, read_demo_file
from schema import FEATURES, PORT, WINDOW


class FixedPredictions:
    def __init__(self, labels):
        self.labels = labels

    def predict(self, frame):
        if tuple(frame.columns) != FEATURES or len(frame) != len(self.labels):
            raise AssertionError("Unexpected prediction input")
        return self.labels


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.demo = Path(self.temp_dir.name) / "example.csv"
        self.example = pd.DataFrame(1.0, index=range(4), columns=list(FEATURES))
        self.expected_labels = [0, 1, 0, 1]

    def request_dashboard(self):
        return create_app(self.demo, FixedPredictions(self.expected_labels)).test_client().get("/")

    # Valid file test
    def test_valid_file_has_one_prediction_per_record(self):
        self.example.to_csv(self.demo, index=False)
        response = self.request_dashboard()
        self.assertEqual(response.status_code, 200)
        self.assertIn('id="total-count">4<', response.get_data(as_text=True))

    # Missing column test
    def test_missing_column_is_rejected(self):
        self.example.drop(columns=FEATURES[0]).to_csv(self.demo, index=False)
        response = self.request_dashboard()
        self.assertEqual(response.status_code, 422)
        self.assertIn("Missing columns: Flow Duration", response.get_data(as_text=True))

    # Invalid value test
    def test_invalid_value_is_rejected(self):
        for invalid in (np.inf, -1, "bad", ""):
            with self.subTest(value=invalid):
                bad = self.example.astype(object)
                bad.loc[0, FEATURES[0]] = invalid
                bad.to_csv(self.demo, index=False)
                response = self.request_dashboard()
                self.assertEqual(response.status_code, 422)
                self.assertIn("Invalid value in record 1, column Flow Duration", response.get_data(as_text=True))

    # Real model output test
    def test_trained_model_returns_binary_predictions(self):
        model = joblib.load(PROJECT / "artifacts" / "random_forest.joblib")
        records = read_demo_file(PROJECT / "demo.csv")
        self.assertEqual(len(FEATURES), 14)
        self.assertEqual(tuple(model.feature_names_in_), FEATURES)
        self.assertEqual(tuple(records.columns), FEATURES)
        predicted = model.predict(records)
        self.assertEqual(len(predicted), len(records))
        self.assertTrue(np.isin(predicted, [0, 1]).all())

    def test_port_and_window_boundaries(self):
        self.example[PORT] = [0, 22, 443, 65535]
        self.example[WINDOW] = [-1, 0, 8192, 65535]
        self.example.to_csv(self.demo, index=False)
        self.assertEqual(self.request_dashboard().status_code, 200)
        for column, value in [(PORT, -1), (PORT, 2.5), (PORT, 65536),
                              (WINDOW, -2), (WINDOW, 0.5), (WINDOW, 65536)]:
            with self.subTest(column=column, value=value):
                bad = self.example.astype(object)
                bad.loc[0, column] = value
                bad.to_csv(self.demo, index=False)
                response = self.request_dashboard()
                self.assertEqual(response.status_code, 422)
                self.assertIn(f"Invalid value in record 1, column {column}.",
                              response.get_data(as_text=True))

    def test_missing_new_features_and_label_leakage(self):
        for column in (PORT, WINDOW):
            with self.subTest(column=column):
                self.example.drop(columns=column).to_csv(self.demo, index=False)
                response = self.request_dashboard()
                self.assertEqual(response.status_code, 422)
                self.assertIn(f"Missing columns: {column}", response.get_data(as_text=True))
        self.example.assign(Label=self.expected_labels).to_csv(self.demo, index=False)
        response = self.request_dashboard()
        self.assertEqual(response.status_code, 422)
        self.assertIn("Unexpected columns: Label", response.get_data(as_text=True))

    # Dashboard counts and alert IDs test
    def test_known_counts_and_alert_records(self):
        self.example.to_csv(self.demo, index=False)
        response = self.request_dashboard()
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        for name, count in (("total", 4), ("normal", 2), ("attack", 2)):
            self.assertIn(f'id="{name}-count">{count}<', html)
        self.assertEqual(html.count("data-alert-record="), 2)
        self.assertIn('data-alert-record="2"', html)
        self.assertIn('data-alert-record="4"', html)


if __name__ == "__main__":
    unittest.main()
