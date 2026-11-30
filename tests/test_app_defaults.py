from __future__ import annotations

import sys
from pathlib import Path
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rally_connect_input_csv_maker.app import (
    DEFAULT_SELECTED_ENDPOINT_HEADERS,
    DEFAULT_SELECT_ALL_ENDPOINTS,
    DEFAULT_SELECT_ALL_EXCEPT_TRUTH,
)
from rally_connect_input_csv_maker.publish import ALL_ENDPOINT_HEADERS, TRUTH_ENDPOINT_HEADER


class AppDefaultTests(TestCase):
    def test_home_screen_defaults_match_requested_startup_state(self) -> None:
        expected = set(ALL_ENDPOINT_HEADERS) - {TRUTH_ENDPOINT_HEADER}

        self.assertEqual(DEFAULT_SELECTED_ENDPOINT_HEADERS, expected)
        self.assertIn("endpoint_DirectTV", DEFAULT_SELECTED_ENDPOINT_HEADERS)
        self.assertNotIn(TRUTH_ENDPOINT_HEADER, DEFAULT_SELECTED_ENDPOINT_HEADERS)
        self.assertFalse(DEFAULT_SELECT_ALL_ENDPOINTS)
        self.assertTrue(DEFAULT_SELECT_ALL_EXCEPT_TRUTH)
