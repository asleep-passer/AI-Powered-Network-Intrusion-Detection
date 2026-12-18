"""Synthetic checks for the local CSV importer and the mixed record list."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from app import create_app
from schema import FEATURES, PORT, WINDOW


class PortPredictor:
    """Return predictable labels so the test can verify row IDs and input order."""

    def predict(self, frame):
        if tuple(frame.columns) != FEATURES:
            raise AssertionError("Only the ordered model features should reach predict()")
        return (frame[PORT] == 22).to_numpy(dtype=int)


class LocalImportTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.demo = Path(directory.name) / "demo.csv"
        self.frame = pd.DataFrame([range(1, len(FEATURES) + 1)] * 3, columns=FEATURES)
        self.frame[PORT] = [53, 22, 443]
        self.frame[WINDOW] = [-1, 29200, 0]
        self.client = create_app(self.demo, PortPredictor()).test_client()

    def analyze(self, data, skip=False, **options):
        options.setdefault("headers", {"X-Local-Import": "1"})
        options.setdefault("content_type", "text/csv")
        url = "/analyze?skip_invalid=1" if skip else "/analyze"
        return self.client.post(url, data=data, **options)

    def test_demo_includes_normal_and_attack_records(self):
        self.frame.to_csv(self.demo, index=False)
        html = self.client.get("/").get_data(as_text=True)
        for number in (1, 2, 3):
            self.assertIn(f'data-record="{number}"', html)
        self.assertIn('data-alert-record="2"', html)
        self.assertNotIn('data-alert-record="1"', html)

    def test_import_orders_features_and_ignores_answers(self):
        data = self.frame.iloc[:, ::-1].assign(Label=[1, 0, 1])
        data.columns = [f" {name} " for name in data.columns]
        response = self.analyze(data.to_csv(index=False).encode("utf-8-sig"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["extra"], 1)
        self.assertEqual(response.json["skipped"], 0)
        for i, label in enumerate([0, 1, 0]):
            self.assertEqual(response.json["rows"][i], [i + 1, label, *self.frame.iloc[i]])
        self.assertEqual(len(response.json["rows"]), 3)

    def test_invalid_csv_structure_is_never_skipped(self):
        data = self.frame.to_csv(index=False)
        missing = self.frame.drop(columns=PORT).to_csv(index=False)
        duplicate = self.frame.assign(**{" " + PORT: 53}).to_csv(index=False)
        for bad in ("", b"\xff", missing, duplicate, data + "1,2\n"):
            with self.subTest(bad=bad):
                response = self.analyze(bad, skip=True)
                self.assertEqual(response.status_code, 422)
                self.assertTrue(response.json["error"])

    def test_skip_is_explicit_and_keeps_original_csv_record_numbers(self):
        self.frame.loc[1, PORT] = 65536
        data = self.frame.to_csv(index=False)
        self.assertEqual(self.analyze(data).status_code, 422)
        result = self.analyze(data, skip=True).json
        self.assertEqual(result["skipped"], 1)
        self.assertEqual([row[0] for row in result["rows"]], [1, 3])
        self.frame[PORT] = -1
        self.assertEqual(self.analyze(self.frame.to_csv(index=False), skip=True).status_code, 422)

    def test_import_requires_a_local_csv_request(self):
        data = self.frame.to_csv(index=False)
        remote = self.analyze(data, environ_overrides={"REMOTE_ADDR": "192.0.2.1"})
        self.assertEqual(remote.status_code, 403)
        self.assertEqual(self.analyze(data, headers={}).status_code, 403)
        self.assertEqual(self.analyze(data, content_type="text/plain").status_code, 415)


if __name__ == "__main__":
    unittest.main()
