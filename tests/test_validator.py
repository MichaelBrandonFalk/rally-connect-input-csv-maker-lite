from __future__ import annotations

import csv
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rally_connect_input_csv_maker.mapper import MappingRules, TargetField
from rally_connect_input_csv_maker.validator import validate_output_csv


class ValidatorTests(TestCase):
    def test_validates_missing_required_and_schema_columns(self) -> None:
        fields = [
            TargetField("assetNameSDVI", "assetNameSDVI", 1),
            TargetField("contentType", "contentType", 2),
            TargetField("titleVod", "titleVod", 3),
            TargetField("genreMain", "genreMain", 4),
            TargetField("director1", "director1", 5),
            TargetField("idSku", "idSku", 6),
            TargetField("idSku_CVP", "idSku_CVP", 7),
        ]
        rules = MappingRules(fields={}, defaults={}, required_fields=["assetNameSDVI", "contentType", "genreMain"])

        with TemporaryDirectory() as directory:
            csv_path = Path(directory) / "bad_output.csv"
            self._write_csv(
                csv_path,
                ["assetNameSDVI", "contentType", "titleVod", "director1", "idSku"],
                [["Asset01", "movie", "Example", "", ""]],
            )

            result = validate_output_csv(csv_path, fields, rules)

        self.assertEqual(result.row_count, 1)
        self.assertGreaterEqual(result.schema_warning_count, 1)
        self.assertTrue(any("Missing required column" in warning.message for warning in result.warnings))
        self.assertTrue(any("Missing template column" in warning.message for warning in result.warnings))
        self.assertTrue(any(warning.field == "genreMain" for warning in result.warnings))
        self.assertTrue(any(warning.field == "director1" for warning in result.warnings))
        self.assertTrue(any(warning.field == "idSku/idSku_CVP" for warning in result.warnings))

    def test_accepts_matching_schema_and_reports_row_warnings(self) -> None:
        fields = [
            TargetField("assetNameSDVI", "assetNameSDVI", 1),
            TargetField("contentType", "contentType", 2),
            TargetField("genreMain", "genreMain", 3),
            TargetField("director1", "director1", 4),
            TargetField("idSku", "idSku", 5),
            TargetField("idSku_CVP", "idSku_CVP", 6),
            TargetField("descriptionShort", "descriptionShort", 7),
        ]
        rules = MappingRules(fields={}, defaults={}, required_fields=["assetNameSDVI", "contentType", "genreMain"])

        with TemporaryDirectory() as directory:
            csv_path = Path(directory) / "output.csv"
            self._write_csv(
                csv_path,
                [field.header for field in fields],
                [["Asset01", "movie", "Drama", "Director", "2439734339505", "", "Short"]],
            )

            result = validate_output_csv(csv_path, fields, rules)

        self.assertEqual(result.row_count, 1)
        self.assertEqual(result.schema_warning_count, 0)
        self.assertFalse(any(warning.field == "assetNameSDVI" for warning in result.warnings))
        self.assertFalse(any(warning.field == "idSku/idSku_CVP" for warning in result.warnings))

    def test_rejects_non_csv_files(self) -> None:
        fields = [TargetField("assetNameSDVI", "assetNameSDVI", 1)]
        rules = MappingRules(fields={}, defaults={}, required_fields=[])

        with TemporaryDirectory() as directory:
            path = Path(directory) / "output.xlsx"
            path.write_text("not a csv", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "CSV files only"):
                validate_output_csv(path, fields, rules)

    def test_warns_for_genre_main_outside_mgx_category_list(self) -> None:
        fields = [TargetField("genreMain", "genreMain", 1)]
        rules = MappingRules(fields={}, defaults={}, required_fields=[])

        with TemporaryDirectory() as directory:
            csv_path = Path(directory) / "output.csv"
            self._write_csv(csv_path, ["genreMain"], [["Kids"], ["For Kids"]])

            result = validate_output_csv(csv_path, fields, rules)

        genre_warnings = [warning for warning in result.warnings if warning.field == "genreMain"]
        self.assertEqual(len(genre_warnings), 1)
        self.assertIn("Kids", genre_warnings[0].message)

    @staticmethod
    def _write_csv(path: Path, headers: list[str], rows: list[list[str]]) -> None:
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(headers)
            writer.writerows(rows)
