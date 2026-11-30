from __future__ import annotations

import sys
from pathlib import Path
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rally_connect_input_csv_maker.mapper import TargetField, load_mapping_rules
from rally_connect_input_csv_maker.mapping_catalog import build_mapping_catalog
from rally_connect_input_csv_maker.publish import ALL_ENDPOINT_HEADERS, apply_publish_endpoints


class PublishEndpointTests(TestCase):
    def test_selected_endpoints_receive_selected_publish_type(self) -> None:
        fields = [
            TargetField(header, header, index)
            for index, header in enumerate(ALL_ENDPOINT_HEADERS, start=1)
        ]
        rows = [{header: None for header in ALL_ENDPOINT_HEADERS}]

        populated = apply_publish_endpoints(
            rows,
            fields,
            "Metadata Update",
            {"endpoint_Amazon", "endpoint_YouTube", "endpoint_DirectTV"},
        )

        self.assertEqual(populated, 3)
        self.assertEqual(rows[0]["endpoint_Amazon"], "Metadata Update")
        self.assertEqual(rows[0]["endpoint_YouTube"], "Metadata Update")
        self.assertEqual(rows[0]["endpoint_DirectTV"], "Metadata Update")
        self.assertIsNone(rows[0]["endpoint_Roku"])
        self.assertIsNone(rows[0]["endpoint_Frndly"])
        self.assertIsNone(rows[0]["endpoint_Truth"])

    def test_unselected_endpoints_are_cleared_even_if_previous_values_exist(self) -> None:
        fields = [
            TargetField(header, header, index)
            for index, header in enumerate(ALL_ENDPOINT_HEADERS, start=1)
        ]
        rows = [{header: "Full Delivery" for header in ALL_ENDPOINT_HEADERS}]

        populated = apply_publish_endpoints(rows, fields, "Full Delete", set())

        self.assertEqual(populated, 0)
        for header in ALL_ENDPOINT_HEADERS:
            self.assertIsNone(rows[0][header])

    def test_unknown_publish_type_falls_back_to_full_delivery(self) -> None:
        fields = [TargetField("endpoint_Roku", "endpoint_Roku", 1)]
        rows = [{"endpoint_Roku": None}]

        apply_publish_endpoints(rows, fields, "Unexpected", {"endpoint_Roku"})

        self.assertEqual(rows[0]["endpoint_Roku"], "Full Delivery")

    def test_mapping_catalog_lists_home_screen_as_endpoint_source(self) -> None:
        rows = build_mapping_catalog([TargetField("endpoint_Amazon", "endpoint_Amazon", 1)], load_mapping_rules())

        self.assertEqual(rows[0]["Source"], "Home screen publish selection")
