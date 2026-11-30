from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rally_connect_input_csv_maker.output_paths import build_output_paths


class OutputPathsTests(TestCase):
    def test_paths_use_input_name_and_underscore_timestamp(self) -> None:
        paths = build_output_paths(
            Path("/tmp/WhatsON output 2026_04_27.xlsx"),
            Path("outputs"),
            datetime(2026, 4, 27, 11, 55, 3),
        )

        self.assertEqual(paths.workbook, Path("outputs/WhatsON_output_2026_04_27_2026_04_27_11_55_03.xlsx"))
        self.assertEqual(paths.csv, Path("outputs/WhatsON_output_2026_04_27_2026_04_27_11_55_03.csv"))
        self.assertEqual(paths.warnings, Path("outputs/WhatsON_output_2026_04_27_2026_04_27_11_55_03_warning.csv"))
