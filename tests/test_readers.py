from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rally_connect_input_csv_maker.readers import read_source, read_source_headers


class ReaderTests(TestCase):
    def test_reads_nested_json_record_list(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "source.json"
            path.write_text(
                json.dumps(
                    {
                        "feed": {
                            "items": [
                                {"title": "One", "metadata": {"season": 1}},
                                {"title": "Two", "metadata": {"season": 2}},
                            ]
                        }
                    }
                ),
                encoding="utf-8",
            )

            records = read_source(path)

        self.assertEqual(len(records), 2)
        self.assertEqual(records[0]["title"], "One")
        self.assertEqual(records[0]["metadata.season"], 1)

    def test_reads_csv_headers_without_source_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "source.csv"
            path.write_text("External reference,Title,Category\nABC,Test,Drama\n", encoding="utf-8")

            headers = read_source_headers(path)

        self.assertEqual(headers, ["External reference", "Title", "Category"])
