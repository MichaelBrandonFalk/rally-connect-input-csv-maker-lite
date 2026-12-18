from __future__ import annotations

import sys
from pathlib import Path
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rally_connect_input_csv_maker.mapper import (
    MappingRules,
    TargetField,
    apply_genre_main_normalization,
    apply_language_defaults,
    apply_premiere_year_fallback,
    apply_rating_defaults,
    load_mapping_rules,
    map_records,
    validate_max_lengths,
    validate_genre_main_values,
    validate_metadata_presence_fields,
    validate_sku_identifier_fields,
)
from rally_connect_input_csv_maker.schema import ENDPOINT_FIELDS


class MapperTests(TestCase):
    def test_maps_common_source_fields_and_generates_asset_name(self) -> None:
        fields = [
            TargetField("assetNameSDVI", "assetNameSDVI", 1),
            TargetField("contentType", "contentType", 2),
            TargetField("titleVod", "titleVod", 3),
            TargetField("titleSeries", "titleSeries", 4),
            TargetField("seasonNumber", "seasonNumber", 5),
            TargetField("episodeAirOrder", "episodeAirOrder", 6),
            TargetField("ratingTV", "ratingTV", 7),
            TargetField("rightsTerritory", "rightsTerritory", 8),
        ]
        record = {
            "Program Title": "The Road Home",
            "Series Name": "County Rescue",
            "Work Type": "Episode",
            "Season": "3",
            "Episode": "5",
            "Rating System": "TV",
            "Rating Value": "TV-PG",
            "_source_file": "sample.csv",
            "_source_row": 2,
        }

        rows, warnings = map_records([record], fields, load_mapping_rules())

        self.assertEqual(rows[0]["contentType"], "episode")
        self.assertEqual(rows[0]["titleVod"], "The Road Home")
        self.assertEqual(rows[0]["seasonNumber"], 3)
        self.assertEqual(rows[0]["episodeAirOrder"], 5)
        self.assertEqual(rows[0]["ratingTV"], "tv-pg")
        self.assertEqual(rows[0]["rightsTerritory"], "US")
        self.assertEqual(rows[0]["assetNameSDVI"], "CntyRscS03E05")
        self.assertEqual(warnings, [])

    def test_maps_product_code_as_episode_number_alias(self) -> None:
        fields = [TargetField("episodeAirOrder", "episodeAirOrder", 1)]

        rows, _ = map_records(
            [{"Episode #": "", "Product code": "107"}],
            fields,
            load_mapping_rules(),
            validate=False,
        )

        self.assertEqual(rows[0]["episodeAirOrder"], 7)

    def test_episode_number_precedes_product_code_when_both_are_present(self) -> None:
        fields = [TargetField("episodeAirOrder", "episodeAirOrder", 1)]

        rows, _ = map_records(
            [{"Episode #": "104", "Product code": "107"}],
            fields,
            load_mapping_rules(),
            validate=False,
        )

        self.assertEqual(rows[0]["episodeAirOrder"], 4)

    def test_reference_confirms_season_prefix_for_episode_orders_of_any_length(self) -> None:
        fields = [TargetField("episodeAirOrder", "episodeAirOrder", 1)]
        cases = [(1, 1, 101), (1, 99, 199), (1, 100, 1100), (1, 101, 1101),
                 (1, 144, 1144), (2, 100, 2100), (10, 144, 10144), (1, 1000, 11000)]
        for season, episode, encoded in cases:
            with self.subTest(season=season, episode=episode):
                for alias in ("Episode #", "Product code"):
                    rows, _ = map_records(
                        [{alias: str(encoded), "External reference": f"ShowS{season:02d}E{episode:02d}"}],
                        fields, load_mapping_rules(), validate=False,
                    )
                    self.assertEqual(rows[0]["episodeAirOrder"], episode)

    def test_plain_triple_digit_episode_is_preserved_when_reference_confirms_it(self) -> None:
        fields = [TargetField("episodeAirOrder", "episodeAirOrder", 1)]
        for episode in (100, 101, 144, 999, 1100):
            with self.subTest(episode=episode):
                rows, _ = map_records(
                    [{"Episode #": episode, "External reference": f"ShowS01E{episode}"}],
                    fields, load_mapping_rules(), validate=False,
                )
                self.assertEqual(rows[0]["episodeAirOrder"], episode)

    def test_conflicting_episode_and_reference_are_not_guessed(self) -> None:
        rows, _ = map_records(
            [{"Episode #": 1100, "External reference": "ShowS01E101"}],
            [TargetField("episodeAirOrder", "episodeAirOrder", 1)], load_mapping_rules(), validate=False,
        )
        self.assertEqual(rows[0]["episodeAirOrder"], 1100)

    def test_maps_on_demand_content_categories_like_category(self) -> None:
        fields = [
            TargetField("titleKeywords", "titleKeywords", 1),
            TargetField("genreMain", "genreMain", 2),
            TargetField("genreSub1", "genreSub1", 3),
            TargetField("genreSub2", "genreSub2", 4),
        ]

        rows, _ = map_records(
            [{"Category": "", "On-demand content categories": "Drama, Family, Mystery"}],
            fields,
            load_mapping_rules(),
            validate=False,
        )

        self.assertEqual(rows[0]["titleKeywords"], "Drama; Family; Mystery")
        self.assertEqual(rows[0]["genreMain"], "Drama")
        self.assertEqual(rows[0]["genreSub1"], "Family")
        self.assertEqual(rows[0]["genreSub2"], "Mystery")

    def test_category_precedes_on_demand_categories_when_both_are_present(self) -> None:
        fields = [
            TargetField("titleKeywords", "titleKeywords", 1),
            TargetField("genreMain", "genreMain", 2),
            TargetField("genreSub1", "genreSub1", 3),
            TargetField("genreSub2", "genreSub2", 4),
        ]

        rows, _ = map_records(
            [
                {
                    "Category": "Drama, Family, Mystery",
                    "On-demand content categories": "Comedy, Romance, Holiday",
                }
            ],
            fields,
            load_mapping_rules(),
            validate=False,
        )

        self.assertEqual(rows[0]["titleKeywords"], "Drama; Family; Mystery")
        self.assertEqual(rows[0]["genreMain"], "Drama")
        self.assertEqual(rows[0]["genreSub1"], "Family")
        self.assertEqual(rows[0]["genreSub2"], "Mystery")

    def test_category_list_prefers_for_kids_as_approved_main_genre(self) -> None:
        fields = [
            TargetField("titleKeywords", "titleKeywords", 1),
            TargetField("genreMain", "genreMain", 2),
            TargetField("genreSub1", "genreSub1", 3),
            TargetField("genreSub2", "genreSub2", 4),
        ]

        rows, _ = map_records(
            [{"Category": "Based on a Book, For Kids, Kids and Family, Kids Only Ages 1-10"}],
            fields,
            load_mapping_rules(),
            validate=False,
        )

        self.assertEqual(rows[0]["genreMain"], "For Kids")
        self.assertEqual(rows[0]["genreSub1"], "Based on a Book")
        self.assertEqual(rows[0]["genreSub2"], "Kids and Family")

    def test_reports_missing_required_fields(self) -> None:
        fields = [
            TargetField("assetNameSDVI", "assetNameSDVI", 1),
            TargetField("SourceMedia", "SourceMedia", 2),
            TargetField("contentType", "contentType", 3),
            TargetField("titleVod", "titleVod", 4),
            TargetField("genreMain", "genreMain", 5),
            TargetField("director1", "director1", 6),
        ]

        rows, warnings = map_records([{"Title": ""}], fields, load_mapping_rules())

        self.assertEqual(len(rows), 1)
        self.assertFalse(any(warning.field == "SourceMedia" for warning in warnings))
        self.assertTrue(any(warning.field == "genreMain" for warning in warnings))
        self.assertTrue(any(warning.field == "director1" for warning in warnings))

    def test_studio_and_production_company_warn_when_required(self) -> None:
        fields = [
            TargetField("SourceMedia", "SourceMedia", 1),
            TargetField("genreMain", "genreMain", 2),
            TargetField("productionCompany", "productionCompany", 3),
            TargetField("studio", "studio", 4),
        ]
        rules = MappingRules(
            fields={},
            defaults={},
            required_fields=["SourceMedia", "genreMain", "productionCompany", "studio"],
        )

        _, warnings = map_records([{}], fields, rules)

        self.assertFalse(any(warning.field == "SourceMedia" for warning in warnings))
        self.assertTrue(any(warning.field == "productionCompany" for warning in warnings))
        self.assertTrue(any(warning.field == "studio" for warning in warnings))
        self.assertTrue(any(warning.field == "genreMain" for warning in warnings))

    def test_maps_whatson_single_production_company_to_both_output_fields(self) -> None:
        fields = [
            TargetField("studio", "studio", 1),
            TargetField("productionCompany", "productionCompany", 2),
        ]

        rows, warnings = map_records(
            [{"Production   company (single)": "Azalea Street Designs, LLC"}],
            fields,
            load_mapping_rules(),
            validate=False,
        )

        self.assertEqual(rows[0]["studio"], "Azalea Street Designs, LLC")
        self.assertEqual(rows[0]["productionCompany"], "Azalea Street Designs, LLC")
        self.assertEqual(warnings, [])

    def test_director_warning_applies_when_custom_required_fields_omit_it(self) -> None:
        fields = [TargetField("director1", "director1", 1)]
        rules = MappingRules(fields={}, defaults={}, required_fields=[])

        _, warnings = map_records([{}], fields, rules)

        self.assertTrue(any(warning.field == "director1" for warning in warnings))

    def test_warns_when_both_sku_identifier_fields_are_blank(self) -> None:
        fields = [
            TargetField("idSku", "idSku", 1),
            TargetField("idSku_CVP", "idSku_CVP", 2),
        ]
        rows = [
            {"idSku": None, "idSku_CVP": None},
            {"idSku": "2439734339505", "idSku_CVP": None},
            {"idSku": None, "idSku_CVP": "M_2452870723619_542521894607"},
        ]

        warnings = validate_sku_identifier_fields(rows, fields)

        self.assertEqual(len(warnings), 1)
        self.assertEqual(warnings[0].field, "idSku/idSku_CVP")

    def test_warns_for_missing_final_metadata_fields(self) -> None:
        fields = [
            TargetField("contentType", "contentType", 1),
            TargetField("descriptionShort", "descriptionShort", 2),
            TargetField("descriptionSeason", "descriptionSeason", 3),
            TargetField("descriptionSeries", "descriptionSeries", 4),
            TargetField("studio", "studio", 5),
            TargetField("productionCompany", "productionCompany", 6),
            TargetField("countryOrigin", "countryOrigin", 7),
            TargetField("productionYear", "productionYear", 8),
            TargetField("premiereDate", "premiereDate", 9),
            TargetField("premiereYear", "premiereYear", 10),
            TargetField("episodeAirOrder", "episodeAirOrder", 11),
        ]
        rows = [
            {"contentType": "movie", "_source_file": "whatson.xlsx", "_source_row": 2},
            {"contentType": "episode", "_source_file": "whatson.xlsx", "_source_row": 3},
        ]

        warnings = validate_metadata_presence_fields(rows, fields)
        movie_fields = [warning.field for warning in warnings if warning.row_number == 1]
        episode_fields = [warning.field for warning in warnings if warning.row_number == 2]

        self.assertEqual(
            movie_fields,
            [
                "descriptionShort",
                "studio",
                "productionCompany",
                "countryOrigin",
                "productionYear",
                "premiereDate",
                "premiereYear",
            ],
        )
        self.assertEqual(
            episode_fields,
            [
                "descriptionShort",
                "studio",
                "productionCompany",
                "countryOrigin",
                "productionYear",
                "premiereDate",
                "premiereYear",
                "descriptionSeason",
                "descriptionSeries",
                "episodeAirOrder",
            ],
        )

    def test_warns_when_all_rating_fields_are_blank(self) -> None:
        fields = [
            TargetField("ratingCSA", "ratingCSA", 1),
            TargetField("ratingMPA", "ratingMPA", 2),
            TargetField("ratingTV", "ratingTV", 3),
        ]
        rows = [
            {"ratingCSA": None, "ratingMPA": "", "ratingTV": None, "_source_file": "whatson.xlsx", "_source_row": 2},
            {"ratingCSA": None, "ratingMPA": "", "ratingTV": "tv-pg", "_source_file": "whatson.xlsx", "_source_row": 3},
        ]

        warnings = validate_metadata_presence_fields(rows, fields)

        self.assertEqual(len(warnings), 1)
        self.assertEqual(warnings[0].row_number, 1)
        self.assertEqual(warnings[0].field, "ratingCSA/ratingMPA/ratingTV")

    def test_country_origin_normalizes_to_movielabs_alpha2_code(self) -> None:
        fields = [TargetField("countryOrigin", "countryOrigin", 1)]

        rows, _ = map_records(
            [
                {"Production regions": "United States"},
                {"Production regions": "U.K."},
                {"Production regions": "Canada; United States"},
            ],
            fields,
            load_mapping_rules(),
            validate=False,
        )

        self.assertEqual([row["countryOrigin"] for row in rows], ["US", "GB", "CA"])

    def test_warns_when_country_origin_is_not_movielabs_alpha2_code(self) -> None:
        fields = [TargetField("countryOrigin", "countryOrigin", 1)]
        rows = [{"countryOrigin": "Atlantis", "_source_file": "whatson.xlsx", "_source_row": 2}]

        warnings = validate_metadata_presence_fields(rows, fields)

        self.assertEqual(len(warnings), 1)
        self.assertEqual(warnings[0].field, "countryOrigin")
        self.assertIn("two-letter MovieLabs ISO 3166 alpha-2", warnings[0].message)

    def test_maps_whatson_program_and_series_rows(self) -> None:
        fields = [
            TargetField("contentType", "contentType", 1),
            TargetField("titleVod", "titleVod", 2),
            TargetField("titleSeries", "titleSeries", 3),
            TargetField("seasonNumber", "seasonNumber", 4),
        ]

        rows, _ = map_records(
            [
                {"Content type": "Program", "Title": "A Wisconsin Christmas Pie"},
                {"Content type": "Series", "Title": "Crossroad Springs", "Parent series": "Crossroad Springs", "Season": 1},
            ],
            fields,
            load_mapping_rules(),
            validate=False,
        )

        self.assertEqual(rows[0]["contentType"], "movie")
        self.assertEqual(rows[1]["contentType"], "season")

    def test_applies_whatson_default_mapping_workbook_rules(self) -> None:
        fields = [
            TargetField("language", "language", 1),
            TargetField("languageSubtitle", "languageSubtitle", 2),
            TargetField("titleKeywords", "titleKeywords", 3),
            TargetField("genreMain", "genreMain", 4),
            TargetField("genreSub1", "genreSub1", 5),
            TargetField("genreSub2", "genreSub2", 6),
            TargetField("runtime", "runtime", 7),
            TargetField("productionCompany", "productionCompany", 8),
            TargetField("studio", "studio", 9),
            TargetField("countryOrigin", "countryOrigin", 10),
            TargetField("descriptionSeries", "descriptionSeries", 11),
            TargetField("descriptionSeason", "descriptionSeason", 12),
            TargetField("descriptionShort", "descriptionShort", 13),
            TargetField("descriptionMedium", "descriptionMedium", 14),
            TargetField("descriptionLong", "descriptionLong", 15),
            TargetField("episodeAirOrder", "episodeAirOrder", 16),
            TargetField("ratingTV", "ratingTV", 17),
            TargetField("rightsAllowDownload", "rightsAllowDownload", 18),
            TargetField("rightsLicenseRightsDescription", "rightsLicenseRightsDescription", 19),
            TargetField("rightsLicenseType", "rightsLicenseType", 20),
            TargetField("rightsPricingTier", "rightsPricingTier", 21),
            TargetField("rightsTerritory", "rightsTerritory", 22),
        ]
        record = {
            "Language 1": "English",
            "Category": "Drama, Family, Mystery",
            "Product duration": "01:23:45",
            "Production company": "Great American Media",
            "Production regions": "United States",
            "Short description": "Short series copy",
            "Listing Description": "Listing copy",
            "Episode #": "126",
            "Parental rating": "[FCC] TV-PG",
        }

        rows, _ = map_records([record], fields, load_mapping_rules(), validate=False)
        row = rows[0]

        self.assertEqual(row["language"], "en-US")
        self.assertEqual(row["languageSubtitle"], "en-US")
        self.assertEqual(row["titleKeywords"], "Drama; Family; Mystery")
        self.assertEqual(row["genreMain"], "Drama")
        self.assertEqual(row["genreSub1"], "Family")
        self.assertEqual(row["genreSub2"], "Mystery")
        self.assertEqual(row["runtime"], "01:23:45")
        self.assertEqual(row["productionCompany"], "Great American Media")
        self.assertEqual(row["studio"], "Great American Media")
        self.assertEqual(row["countryOrigin"], "US")
        self.assertEqual(row["descriptionSeries"], "Short series copy")
        self.assertEqual(row["descriptionSeason"], "Short series copy")
        self.assertEqual(row["descriptionShort"], "Listing copy")
        self.assertEqual(row["descriptionMedium"], "Listing copy")
        self.assertEqual(row["descriptionLong"], "Listing copy")
        self.assertEqual(row["episodeAirOrder"], 26)
        self.assertEqual(row["ratingTV"], "tv-pg")
        self.assertFalse(row["rightsAllowDownload"])
        self.assertEqual(row["rightsLicenseRightsDescription"], "SWP")
        self.assertEqual(row["rightsLicenseType"], "SVOD")
        self.assertEqual(row["rightsPricingTier"], "Category")
        self.assertEqual(row["rightsTerritory"], "US")

    def test_maps_whatson_cast_sorted_to_first_four_actor_fields(self) -> None:
        fields = [
            TargetField("actorName1", "actorName1", 1),
            TargetField("actorOrder1", "actorOrder1", 2),
            TargetField("actorName2", "actorName2", 3),
            TargetField("actorOrder2", "actorOrder2", 4),
            TargetField("actorName3", "actorName3", 5),
            TargetField("actorOrder3", "actorOrder3", 6),
            TargetField("actorName4", "actorName4", 7),
            TargetField("actorOrder4", "actorOrder4", 8),
        ]
        rows, _ = map_records(
            [
                {
                    "Cast (sorted)": (
                        "Jonathan Stoddard, Emily Alatalo, Shaun Johnston, Kate Drummond, "
                        "Brittany Underwood"
                    )
                }
            ],
            fields,
            load_mapping_rules(),
            validate=False,
        )

        self.assertEqual(rows[0]["actorName1"], "Jonathan Stoddard")
        self.assertEqual(rows[0]["actorOrder1"], 1)
        self.assertEqual(rows[0]["actorName2"], "Emily Alatalo")
        self.assertEqual(rows[0]["actorOrder2"], 2)
        self.assertEqual(rows[0]["actorName3"], "Shaun Johnston")
        self.assertEqual(rows[0]["actorOrder3"], 3)
        self.assertEqual(rows[0]["actorName4"], "Kate Drummond")
        self.assertEqual(rows[0]["actorOrder4"], 4)

    def test_endpoint_outputs_remain_blank_from_sources_and_defaults(self) -> None:
        fields = [
            TargetField(header, header, index)
            for index, header in enumerate(sorted(ENDPOINT_FIELDS), start=1)
        ]
        rules = MappingRules(
            fields={},
            defaults={header: "Full Delivery" for header in ENDPOINT_FIELDS},
            required_fields=[],
        )
        record = {header: "Full Delivery" for header in ENDPOINT_FIELDS}

        rows, _ = map_records([record], fields, rules, validate=False)

        for field in fields:
            self.assertIsNone(rows[0][field.key])

    def test_placeholder_only_rating_is_blank_for_later_enrichment(self) -> None:
        fields = [
            TargetField("ratingTV", "ratingTV", 1),
            TargetField("ratingMPA", "ratingMPA", 2),
            TargetField("ratingCSA", "ratingCSA", 3),
        ]
        rows, _ = map_records(
            [
                {
                    "Parental rating": "[FCC]",
                    "ratingMPA": "MPAA",
                    "ratingCSA": "[CCNR]",
                }
            ],
            fields,
            load_mapping_rules(),
            validate=False,
        )

        self.assertIsNone(rows[0]["ratingTV"])
        self.assertIsNone(rows[0]["ratingMPA"])
        self.assertIsNone(rows[0]["ratingCSA"])

    def test_rating_with_scheme_and_value_keeps_rating_value(self) -> None:
        fields = [
            TargetField("ratingTV", "ratingTV", 1),
            TargetField("ratingMPA", "ratingMPA", 2),
        ]
        rows, _ = map_records(
            [
                {
                    "Parental rating": "FCC [FCC] TV-PG",
                    "ratingMPA": "[MPAA] PG",
                }
            ],
            fields,
            load_mapping_rules(),
            validate=False,
        )

        self.assertEqual(rows[0]["ratingTV"], "tv-pg")
        self.assertEqual(rows[0]["ratingMPA"], "pg")

    def test_plain_pg_parental_rating_gets_tv_prefix(self) -> None:
        fields = [TargetField("ratingTV", "ratingTV", 1)]

        rows, _ = map_records([{"Parental rating": "PG"}], fields, load_mapping_rules(), validate=False)

        self.assertEqual(rows[0]["ratingTV"], "tv-pg")

    def test_whatson_default_regulator_rating_maps_to_tv_pg(self) -> None:
        fields = [TargetField("ratingTV", "ratingTV", 1)]

        rows, _ = map_records(
            [
                {"Parental rating and regulator (default regulator)": "PG"},
                {"Parental rating and regulator (default regulator)": "[FCC] TV-PG"},
                {"Parental rating and regulator (default regulator)": "FCC [FCC] TV-PG"},
                {"Parental rating and regulator (default regulator)": "[FCC] TV-G"},
            ],
            fields,
            load_mapping_rules(),
            validate=False,
        )

        self.assertEqual([row["ratingTV"] for row in rows], ["tv-pg", "tv-pg", "tv-pg", "tv-g"])

    def test_tv_rating_variants_normalize_to_tv_dash_format(self) -> None:
        fields = [TargetField("ratingTV", "ratingTV", 1)]

        rows, _ = map_records(
            [
                {"Parental rating": "G"},
                {"Parental rating": "TV PG"},
                {"Parental rating": "14"},
                {"Parental rating": "TV14"},
            ],
            fields,
            load_mapping_rules(),
            validate=False,
        )

        self.assertEqual([row["ratingTV"] for row in rows], ["tv-g", "tv-pg", "tv-14", "tv-14"])

    def test_warns_only_selected_description_fields_over_150_characters(self) -> None:
        fields = [
            TargetField("descriptionShort", "descriptionShort", 1),
            TargetField("descriptionSeason", "descriptionSeason", 2),
            TargetField("descriptionSeries", "descriptionSeries", 3),
            TargetField("descriptionLong", "descriptionLong", 4),
            TargetField("titleVod", "titleVod", 5),
        ]
        rows = [
            {
                "descriptionShort": "x" * 151,
                "descriptionSeason": "y" * 150,
                "descriptionSeries": "z" * 151,
                "descriptionLong": "a" * 200,
                "titleVod": "b" * 200,
                "_source_file": "sample.csv",
                "_source_row": 2,
            }
        ]

        warnings = validate_max_lengths(rows, fields)

        self.assertEqual([warning.field for warning in warnings], ["descriptionShort", "descriptionSeries"])
        self.assertIn("151 characters", warnings[0].message)

    def test_sku_fields_reject_invalid_cvp_shapes_and_preserve_direct_idsku(self) -> None:
        fields = [
            TargetField("idSku", "idSku", 1),
            TargetField("idSku_CVP", "idSku_CVP", 2),
            TargetField("vodSeriesId (SKU)", "vodSeriesId (SKU)", 3),
            TargetField("vodSeriesId (SKU)_CVP", "vodSeriesId (SKU)_CVP", 4),
        ]

        rows, _ = map_records(
            [
                {
                    "idSku": "9999999999999",
                    "NewSku": "2439734339505",
                    "ContentID": "SH059862240000",
                    "ParentSeriesMediaID": "540224550492",
                    "Series ContentID": "S_2439734339505_540224550485",
                }
            ],
            fields,
            load_mapping_rules(),
            validate=False,
        )

        self.assertEqual(rows[0]["idSku"], "9999999999999")
        self.assertIsNone(rows[0]["idSku_CVP"])
        self.assertEqual(rows[0]["vodSeriesId (SKU)"], "540224550492")
        self.assertEqual(rows[0]["vodSeriesId (SKU)_CVP"], "S_2439734339505_540224550485")

    def test_direct_sku_input_wins_over_source_aliases(self) -> None:
        fields = [
            TargetField("idSku", "idSku", 1),
            TargetField("idSku_CVP", "idSku_CVP", 2),
        ]

        rows, _ = map_records(
            [
                {
                    "idSku": "9999999999999",
                    "NewSku": "2439734339505",
                    "idSku_CVP": "M_2452870723619_542521894607",
                    "ContentID": "M_1000000000001_100000000002",
                }
            ],
            fields,
            load_mapping_rules(),
            validate=False,
        )

        self.assertEqual(rows[0]["idSku"], "9999999999999")
        self.assertEqual(rows[0]["idSku_CVP"], "M_2452870723619_542521894607")

    def test_vod_id_sku_maps_to_idsku(self) -> None:
        fields = [TargetField("idSku", "idSku", 1)]

        rows, _ = map_records([{"VOD ID SKU": "2439734339505"}], fields, load_mapping_rules(), validate=False)

        self.assertEqual(rows[0]["idSku"], "2439734339505")

    def test_vod_id_sku_cvp_maps_to_idsku_cvp(self) -> None:
        fields = [TargetField("idSku_CVP", "idSku_CVP", 1)]

        rows, _ = map_records(
            [{"VOD ID SKU CVP": "S1_E1_1983719491888_476180518529"}],
            fields,
            load_mapping_rules(),
            validate=False,
        )

        self.assertEqual(rows[0]["idSku_CVP"], "S1_E1_1983719491888_476180518529")

    def test_custom_mapping_cannot_use_retailer_id_for_sku_fields(self) -> None:
        fields = [
            TargetField("idSku", "idSku", 1),
            TargetField("idSku_CVP", "idSku_CVP", 2),
        ]
        rules = MappingRules(
            fields={"idSku": ["RetailerID"], "idSku_CVP": ["idTMS"]},
            defaults={},
            required_fields=[],
        )

        rows, _ = map_records(
            [{"RetailerID": "2439734339505", "idTMS": "M_2452870723619_542521894607"}],
            fields,
            rules,
            validate=False,
        )

        self.assertIsNone(rows[0]["idSku"])
        self.assertIsNone(rows[0]["idSku_CVP"])

    def test_normalizes_whatson_mpx_ids_for_cvp_matching(self) -> None:
        fields = [
            TargetField("idMedia (MediaGenix)", "idMedia (MediaGenix)", 1),
            TargetField("idProduct (MediaGenix)", "idProduct (MediaGenix)", 2),
        ]

        rows, _ = map_records(
            [
                {
                    "MPX Media ID": "http://data.media.theplatform.com/media/data/Media/2492707395819",
                    "MPX Program ID": "546994214942.0",
                }
            ],
            fields,
            load_mapping_rules(),
            validate=False,
        )

        self.assertEqual(rows[0]["idMedia (MediaGenix)"], "2492707395819")
        self.assertEqual(rows[0]["idProduct (MediaGenix)"], "546994214942")

    def test_maps_whatson_mpx_guid_to_idguid(self) -> None:
        fields = [TargetField("IdGUID", "IdGUID", 1)]

        rows, _ = map_records([{"MPX GUID": "S_series-guid"}], fields, load_mapping_rules(), validate=False)

        self.assertEqual(rows[0]["IdGUID"], "S_series-guid")

    def test_maps_whatson_date_1_and_additional_description_2(self) -> None:
        fields = [
            TargetField("premiereDate", "premiereDate", 1),
            TargetField("descriptionSeason", "descriptionSeason", 2),
        ]

        rows, _ = map_records(
            [{"Date 1": "8/30/2025", "Additional Description 2": "Season-level description"}],
            fields,
            load_mapping_rules(),
            validate=False,
        )

        self.assertEqual(rows[0]["premiereDate"], "2025-08-30")
        self.assertEqual(rows[0]["descriptionSeason"], "Season-level description")

    def test_maps_whatson_date1_without_space_to_premiere_date(self) -> None:
        fields = [TargetField("premiereDate", "premiereDate", 1)]

        rows, _ = map_records([{"Date1": "9/5/2026"}], fields, load_mapping_rules(), validate=False)

        self.assertEqual(rows[0]["premiereDate"], "2026-09-05")

    def test_premiere_date_enforces_iso_date_output(self) -> None:
        fields = [TargetField("premiereDate", "premiereDate", 1)]

        rows, _ = map_records(
            [
                {"Date 1": "2026/09/05"},
                {"Date 1": "9/5/2026"},
                {"Date 1": "2026-09-05T12:34:56Z"},
                {"Date 1": "2026"},
            ],
            fields,
            load_mapping_rules(),
            validate=False,
        )

        self.assertEqual(
            [row["premiereDate"] for row in rows],
            ["2026-09-05", "2026-09-05", "2026-09-05", "2026-01-01"],
        )

    def test_invalid_premiere_date_is_blank_and_warning_eligible(self) -> None:
        fields = [TargetField("premiereDate", "premiereDate", 1)]

        rows, _ = map_records([{"Date 1": "September TBD"}], fields, load_mapping_rules(), validate=False)
        warnings = validate_metadata_presence_fields(rows, fields)

        self.assertIsNone(rows[0]["premiereDate"])
        self.assertEqual([warning.field for warning in warnings], ["premiereDate"])

    def test_applies_premiere_year_fallback_only_when_date_is_blank(self) -> None:
        fields = [
            TargetField("premiereDate", "premiereDate", 1),
            TargetField("premiereYear", "premiereYear", 2),
        ]
        rows = [
            {"premiereDate": None, "premiereYear": "2024"},
            {"premiereDate": "2023-05-04", "premiereYear": "2022"},
            {"premiereDate": None, "premiereYear": None},
        ]

        applied = apply_premiere_year_fallback(rows, fields)

        self.assertEqual(applied, 1)
        self.assertEqual(rows[0]["premiereDate"], "2024-01-01")
        self.assertEqual(rows[1]["premiereDate"], "2023-05-04")
        self.assertIsNone(rows[2]["premiereDate"])

    def test_final_premiere_fallbacks_derive_year_and_date_without_overwriting(self) -> None:
        fields = [
            TargetField("premiereDate", "premiereDate", 1),
            TargetField("premiereYear", "premiereYear", 2),
            TargetField("productionYear", "productionYear", 3),
        ]
        rows = [
            {"premiereDate": "2022-01-01", "premiereYear": None, "productionYear": None},
            {"premiereDate": None, "premiereYear": None, "productionYear": "2024"},
            {"premiereDate": "2020-05-04", "premiereYear": "2020", "productionYear": "2024"},
        ]

        applied = apply_premiere_year_fallback(rows, fields)

        self.assertEqual(applied, 3)
        self.assertEqual(rows[0]["premiereYear"], 2022)
        self.assertEqual(rows[0]["premiereDate"], "2022-01-01")
        self.assertEqual(rows[1]["premiereYear"], 2024)
        self.assertEqual(rows[1]["premiereDate"], "2024-01-01")
        self.assertEqual(rows[2]["premiereYear"], "2020")
        self.assertEqual(rows[2]["premiereDate"], "2020-05-04")

    def test_final_premiere_pass_enforces_iso_dates_on_existing_values(self) -> None:
        fields = [
            TargetField("premiereDate", "premiereDate", 1),
            TargetField("premiereYear", "premiereYear", 2),
            TargetField("productionYear", "productionYear", 3),
        ]
        rows = [
            {"premiereDate": "2026/07/01", "premiereYear": None, "productionYear": None},
            {"premiereDate": "Premiere TBD", "premiereYear": None, "productionYear": "2024"},
        ]

        apply_premiere_year_fallback(rows, fields)

        self.assertEqual(rows[0]["premiereDate"], "2026-07-01")
        self.assertEqual(rows[0]["premiereYear"], 2026)
        self.assertEqual(rows[1]["premiereDate"], "2024-01-01")
        self.assertEqual(rows[1]["premiereYear"], 2024)

    def test_final_language_defaults_fill_blanks_without_overwriting(self) -> None:
        fields = [
            TargetField("language", "language", 1),
            TargetField("languageSubtitle", "languageSubtitle", 2),
        ]
        rows = [
            {"language": None, "languageSubtitle": ""},
            {"language": "es-US", "languageSubtitle": "en-US"},
        ]

        applied = apply_language_defaults(rows, fields)

        self.assertEqual(applied, 2)
        self.assertEqual(rows[0]["language"], "en-US")
        self.assertEqual(rows[0]["languageSubtitle"], "en-US")
        self.assertEqual(rows[1]["language"], "es-US")
        self.assertEqual(rows[1]["languageSubtitle"], "en-US")

    def test_final_rating_default_sets_tv_pg_when_all_rating_fields_are_blank(self) -> None:
        fields = [
            TargetField("ratingCSA", "ratingCSA", 1),
            TargetField("ratingMPA", "ratingMPA", 2),
            TargetField("ratingTV", "ratingTV", 3),
        ]
        rows = [
            {"ratingCSA": None, "ratingMPA": "", "ratingTV": None},
            {"ratingCSA": "pg", "ratingMPA": None, "ratingTV": None},
            {"ratingCSA": None, "ratingMPA": None, "ratingTV": "tv-g"},
        ]

        applied = apply_rating_defaults(rows, fields)

        self.assertEqual(applied, 1)
        self.assertEqual(rows[0]["ratingTV"], "tv-pg")
        self.assertEqual(rows[1]["ratingTV"], None)
        self.assertEqual(rows[2]["ratingTV"], "tv-g")

    def test_final_genre_main_normalization_changes_animation_to_for_kids(self) -> None:
        fields = [TargetField("genreMain", "genreMain", 1)]
        rows = [
            {"genreMain": "Animation"},
            {"genreMain": " animation "},
            {"genreMain": "Kids"},
            {"genreMain": "for kids"},
            {"genreMain": "Drama"},
            {"genreMain": None},
        ]

        applied = apply_genre_main_normalization(rows, fields)

        self.assertEqual(applied, 4)
        self.assertEqual(
            [row["genreMain"] for row in rows],
            ["For Kids", "For Kids", "For Kids", "For Kids", "Drama", None],
        )

    def test_warns_when_final_genre_main_is_not_in_mgx_list(self) -> None:
        fields = [TargetField("genreMain", "genreMain", 1)]
        rows = [
            {"genreMain": "For Kids", "_source_file": "input.xlsx", "_source_row": 2},
            {"genreMain": "Based on a Book", "_source_file": "input.xlsx", "_source_row": 3},
            {"genreMain": None, "_source_file": "input.xlsx", "_source_row": 4},
        ]

        warnings = validate_genre_main_values(rows, fields)

        self.assertEqual(len(warnings), 1)
        self.assertEqual(warnings[0].field, "genreMain")
        self.assertIn("Based on a Book", warnings[0].message)
        self.assertIn("MGX Category Genre List 2026_11_11", warnings[0].message)
