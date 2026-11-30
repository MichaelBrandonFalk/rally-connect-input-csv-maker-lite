from __future__ import annotations

import sys
from pathlib import Path
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rally_connect_input_csv_maker.mapper import TargetField, load_mapping_rules
from rally_connect_input_csv_maker.mapping_catalog import build_mapping_catalog


class MappingCatalogTests(TestCase):
    def test_lists_exact_whatson_source_field_matches(self) -> None:
        fields = [
            TargetField("assetNameSDVI", "assetNameSDVI", 1),
            TargetField("titleVod", "titleVod", 2),
        ]
        rows = build_mapping_catalog(
            fields,
            load_mapping_rules(),
            source_headers=["External reference", "Title", "Unrelated"],
        )

        asset_row = next(row for row in rows if row["Output Field"] == "assetNameSDVI" and row["Priority"] == 1)
        title_row = next(row for row in rows if row["Output Field"] == "titleVod" and row["Priority"] == 1)

        self.assertIn("Matched WhatsOn fields: External reference", asset_row["Details"])
        self.assertIn("Matched WhatsOn fields: Title", title_row["Details"])

    def test_lists_whatson_cast_sorted_for_actor_fields(self) -> None:
        fields = [
            TargetField("actorName1", "actorName1", 1),
            TargetField("actorOrder1", "actorOrder1", 2),
        ]
        rows = build_mapping_catalog(fields, load_mapping_rules(), source_headers=["Cast (sorted)"])

        actor_row = next(
            row
            for row in rows
            if row["Output Field"] == "actorName1" and row["Source"] == "WhatsOn Cast (sorted)"
        )
        order_row = next(
            row
            for row in rows
            if row["Output Field"] == "actorOrder1" and row["Source"] == "WhatsOn Cast (sorted)"
        )

        self.assertIn("Matched WhatsOn fields: Cast (sorted)", actor_row["Details"])
        self.assertIn("first four cast names", actor_row["Behavior"])
        self.assertIn("actorName1", order_row["Behavior"])

    def test_lists_new_whatson_header_aliases(self) -> None:
        fields = [
            TargetField("episodeAirOrder", "episodeAirOrder", 1),
            TargetField("genreSub1", "genreSub1", 2),
        ]
        rows = build_mapping_catalog(
            fields,
            load_mapping_rules(),
            source_headers=["Product code", "On-demand content categories"],
        )

        episode_row = next(
            row
            for row in rows
            if row["Output Field"] == "episodeAirOrder"
            and row["Source"] == "WhatsOn and row-producing sources"
        )
        category_row = next(
            row
            for row in rows
            if row["Output Field"] == "genreSub1" and row["Source"] == "WhatsOn category fields"
        )

        self.assertIn("Matched WhatsOn fields: Product code", episode_row["Details"])
        self.assertIn("Matched WhatsOn fields: On-demand content categories", category_row["Details"])
        self.assertIn("Product code as its fallback", episode_row["Transform / Formula"])

    def test_lists_single_production_company_for_both_output_fields(self) -> None:
        fields = [
            TargetField("studio", "studio", 1),
            TargetField("productionCompany", "productionCompany", 2),
        ]
        rows = build_mapping_catalog(
            fields,
            load_mapping_rules(),
            source_headers=["Production company (single)"],
        )

        for output_field in ("studio", "productionCompany"):
            row = next(
                mapping
                for mapping in rows
                if mapping["Output Field"] == output_field
                and mapping["Source"] == "WhatsOn and row-producing sources"
            )
            self.assertIn("Matched WhatsOn fields: Production company (single)", row["Details"])
            self.assertIn("maps to both studio and productionCompany", row["Transform / Formula"])

    def test_lists_transform_details_for_premiere_date(self) -> None:
        fields = [TargetField("premiereDate", "premiereDate", 1)]

        rows = build_mapping_catalog(fields, load_mapping_rules(), source_headers=["Date 1"])
        row = next(mapping for mapping in rows if mapping["Output Field"] == "premiereDate")

        self.assertIn("Transform / Formula", row)
        self.assertIn("YYYY-MM-DD", row["Transform / Formula"])
        self.assertIn("Unparseable nonblank values are blanked", row["Transform / Formula"])

    def test_lists_final_genre_main_normalization(self) -> None:
        fields = [TargetField("genreMain", "genreMain", 1)]

        rows = build_mapping_catalog(fields, load_mapping_rules(), source_headers=["Category"])
        row = next(
            mapping
            for mapping in rows
            if mapping["Output Field"] == "genreMain" and mapping["Source"] == "Final pass normalization"
        )

        self.assertIn("Animation -> For Kids", row["Details"])
        self.assertIn("Kids -> For Kids", row["Details"])
        self.assertIn("MGX Category Genre List 2026_11_11", row["Behavior"])
        self.assertIn("values outside the MGX list warn", row["Transform / Formula"])

    def test_lists_final_rating_default_and_whatson_default_regulator_alias(self) -> None:
        fields = [TargetField("ratingTV", "ratingTV", 1)]

        rows = build_mapping_catalog(
            fields,
            load_mapping_rules(),
            source_headers=["Parental rating and regulator (default regulator)"],
        )
        source_row = next(
            mapping
            for mapping in rows
            if mapping["Output Field"] == "ratingTV" and mapping["Source"] == "WhatsOn and row-producing sources"
        )
        default_row = next(
            mapping
            for mapping in rows
            if mapping["Output Field"] == "ratingTV" and mapping["Source"] == "Final pass default"
        )

        self.assertIn("Parental rating and regulator (default regulator)", source_row["Details"])
        self.assertIn("ratingTV is set to tv-pg", default_row["Behavior"])
        self.assertIn("ratingTV defaults to tv-pg", default_row["Transform / Formula"])
