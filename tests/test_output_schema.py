from __future__ import annotations

import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from openpyxl import Workbook, load_workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rally_connect_input_csv_maker.mapper import TargetField, extract_template_fields
from rally_connect_input_csv_maker.schema import bundled_template_path
from rally_connect_input_csv_maker.workbook import write_workbook


class OutputSchemaTests(TestCase):
    def test_bundled_template_fields_exclude_rights_drm_required(self) -> None:
        fields = extract_template_fields(bundled_template_path())

        self.assertNotIn("rightsDRMrequired", [field.header for field in fields])

    def test_directtv_endpoint_precedes_truth_in_bundled_template(self) -> None:
        headers = [field.header for field in extract_template_fields(bundled_template_path())]

        directtv_index = headers.index("endpoint_DirectTV")
        self.assertEqual(headers[directtv_index + 1], "endpoint_Truth")

    def test_workbook_output_deletes_rights_drm_required_column(self) -> None:
        with TemporaryDirectory() as directory:
            template_path = Path(directory) / "template.xlsx"
            output_path = Path(directory) / "output.xlsx"
            workbook = Workbook()
            worksheet = workbook.active
            worksheet.title = "Template"
            worksheet.append(["assetNameSDVI", "rightsDRMrequired", "titleVod"])
            worksheet.append([])
            worksheet.append(["old", "old drm", "old title"])
            workbook.save(template_path)

            fields = [
                TargetField("assetNameSDVI", "assetNameSDVI", 1),
                TargetField("titleVod", "titleVod", 3),
            ]
            write_workbook(
                template_path,
                output_path,
                [{"assetNameSDVI": "Asset01", "titleVod": "Title 01"}],
                fields,
            )

            output = load_workbook(output_path, read_only=True)
            worksheet = output["Template"]
            headers = [worksheet.cell(1, column).value for column in range(1, worksheet.max_column + 1)]
            values = [worksheet.cell(3, column).value for column in range(1, worksheet.max_column + 1)]
            output.close()

        self.assertEqual(headers, ["assetNameSDVI", "titleVod"])
        self.assertEqual(values, ["Asset01", "Title 01"])
