import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "dynamic-etl" / "backend"
sys.path.insert(0, str(BACKEND))

from local_storage import LocalStorageManager
from phase0_validation import Phase0Validator
from phase2_schema import CanonicalSchema
from pipeline import filter_records, history_entry, prepare_upload


class PipelineTests(unittest.TestCase):
    def test_validation_checks_suffix_and_json_contents(self):
        self.assertFalse(Phase0Validator.validate_file_extension("example.json.exe")[0])
        for content in [b'  {"id": 1}', b'[{"id": 1}]']:
            self.assertTrue(Phase0Validator.validate_upload_contract(
                "test", "records.json", content, "application/json"
            )["contract_met"])
        self.assertFalse(Phase0Validator.validate_upload_contract(
            "test", "records.json", b'not json', "application/json"
        )["contract_met"])
        self.assertFalse(Phase0Validator.validate_upload_contract(
            "test", "records.csv", b'a,b', "application/json"
        )["contract_met"])

    def test_schema_is_derived_from_full_json(self):
        content = json.dumps([{"description": "a" * 250, "customer_id": 17}]).encode()
        result = prepare_upload(" test ", content, "records.json", "application/json")
        self.assertEqual(result["source_id"], "test")
        fields = result["schema"]["fields"]
        self.assertIn("customer_id", [field["name"] for field in fields])
        self.assertIn("integer", [field["type"] for field in fields])
        self.assertTrue(any("a" * 250 in record["text"] for record in result["records"]))
        canonical = result["canonical_schema"]
        self.assertEqual(canonical.to_dict(), CanonicalSchema.from_dict(canonical.to_dict()).to_dict())

    def test_search_no_matches(self):
        records = [{"text": "Hello world"}]
        self.assertEqual(filter_records(records, "HELLO"), records)
        self.assertEqual(filter_records(records, "missing"), [])

    def test_other_document_formats(self):
        samples = [
            ("notes.md", "text/markdown", b"Title: Example"),
            ("events.csv", "text/csv", b"id,name\n1,Alice\n2,Bob"),
            ("table.html", "text/html", b"<table><tr><th>Id</th></tr><tr><td>1</td></tr></table>"),
            ("notes.txt", "text/plain", b"Example notes"),
        ]
        for filename, mime_type, content in samples:
            with self.subTest(filename=filename):
                result = prepare_upload("example", content, filename, mime_type)
                self.assertTrue(result["records"])
                self.assertTrue(result["schema"]["fields"])

    def test_schema_comparison(self):
        before = {"fields": [{"path": "$.id", "type": "text", "nullable": True}]}
        after = {"fields": [{"path": "$.id", "type": "integer", "nullable": True},
                            {"path": "$.name", "type": "text", "nullable": True}]}
        self.assertEqual(history_entry(after, before)["diff_summary"],
                         {"added_fields": 1, "removed_fields": 0, "modified_fields": 1})

    def test_storage_round_trip_and_rollback(self):
        previous_path = LocalStorageManager.DB_PATH
        with tempfile.TemporaryDirectory() as directory:
            try:
                LocalStorageManager.DB_PATH = Path(directory) / "data" / "test.db"
                LocalStorageManager.initialize_db()
                for value in (1, 2):
                    data = json.dumps({"value": value}).encode()
                    result = prepare_upload("source", data, "records.json", "application/json")
                    LocalStorageManager.save_processed_upload(result, "records.json", "application/json", data)
                state = LocalStorageManager.load_sources()["source"]
                self.assertEqual(len(state["versions"]), 2)
                self.assertEqual(state["records"], result["records"])
                self.assertEqual(state["canonical"], result["canonical_schema"].to_dict())
                # A duplicate schema ID causes the whole new transaction to fail.
                failed = {**result, "file_id": "should_rollback"}
                with self.assertRaises(sqlite3.IntegrityError):
                    LocalStorageManager.save_processed_upload(failed, "records.json", "application/json", data)
                self.assertEqual(len(LocalStorageManager.get_uploads("source")), 2)
            finally:
                LocalStorageManager.DB_PATH = previous_path


class DashboardTests(unittest.TestCase):
    def test_dashboard_starts(self):
        import os
        from unittest.mock import patch
        try:
            from streamlit.testing.v1 import AppTest
        except ImportError:
            self.skipTest("Streamlit not installed")
        with patch.dict(os.environ, {"ETL_STORAGE_MODE": "session"}):
            app = AppTest.from_file(str(BACKEND / "streamlit_app.py")).run(timeout=30)
            self.assertEqual(len(app.exception), 0, str(app.exception))

    def test_dashboard_restores_local_upload(self):
        import os
        from unittest.mock import patch
        try:
            from streamlit.testing.v1 import AppTest
        except ImportError:
            self.skipTest("Streamlit not installed")
        previous_path = LocalStorageManager.DB_PATH
        with tempfile.TemporaryDirectory() as directory:
            try:
                LocalStorageManager.DB_PATH = Path(directory) / "test.db"
                LocalStorageManager.initialize_db()
                data = b"Only one text record"
                result = prepare_upload("test", data, "notes.txt", "text/plain")
                LocalStorageManager.save_processed_upload(result, "notes.txt", "text/plain", data)
                with patch.dict(os.environ, {"ETL_STORAGE_MODE": "local"}):
                    app = AppTest.from_file(str(BACKEND / "streamlit_app.py")).run(timeout=30)
                    self.assertEqual(len(app.exception), 0, str(app.exception))
                    self.assertTrue(any(metric.label == "📂 Sources" and metric.value == "1"
                                        for metric in app.metric))
            finally:
                LocalStorageManager.DB_PATH = previous_path


if __name__ == "__main__":
    unittest.main()
