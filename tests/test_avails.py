from __future__ import annotations

import sys
import tempfile
from pathlib import Path
from unittest import TestCase

from openpyxl import Workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rally_connect_input_csv_maker.avails import (
    apply_avails_dates,
    clear_avails_dates,
    validate_avails_parent_sku_conflicts,
)
from rally_connect_input_csv_maker.mapper import TargetField, load_mapping_rules, map_records


class AvailsDateTests(TestCase):
    def test_avails_dates_override_matching_rows_without_creating_rows(self) -> None:
        fields = [
            TargetField("assetNameSDVI", "assetNameSDVI", 1),
            TargetField("assetVodStartDate", "assetVodStartDate", 2),
            TargetField("assetVodEndDate", "assetVodEndDate", 3),
        ]
        rows = [
            {
                "assetNameSDVI": "MOV123",
                "assetVodStartDate": "2026-01-01",
                "assetVodEndDate": "2026-12-31",
            }
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            avails = Path(temp_dir) / "avails.csv"
            avails.write_text(
                "ExternalReference,VOD Start Date,VOD End Date\nMOV123,7/1/2026,7/1/2027\n",
                encoding="utf-8",
            )

            matches = apply_avails_dates(rows, fields, [avails])

        self.assertEqual(len(rows), 1)
        self.assertEqual(len(matches), 1)
        self.assertEqual(rows[0]["assetVodStartDate"], "2026-07-01")
        self.assertEqual(rows[0]["assetVodEndDate"], "2027-07-01")

    def test_clears_non_avails_vod_dates_before_avails_pass(self) -> None:
        fields = [
            TargetField("assetVodStartDate", "assetVodStartDate", 1),
            TargetField("assetVodEndDate", "assetVodEndDate", 2),
            TargetField("premiereDate", "premiereDate", 3),
        ]
        rows = [
            {
                "assetVodStartDate": "2026-01-01",
                "assetVodEndDate": "2027-01-01",
                "premiereDate": "2025-01-01",
            }
        ]

        clear_avails_dates(rows, fields)

        self.assertIsNone(rows[0]["assetVodStartDate"])
        self.assertIsNone(rows[0]["assetVodEndDate"])
        self.assertEqual(rows[0]["premiereDate"], "2025-01-01")

    def test_avails_matching_uses_sku_identifiers(self) -> None:
        fields = [
            TargetField("idSku", "idSku", 1),
            TargetField("assetVodStartDate", "assetVodStartDate", 2),
            TargetField("assetVodEndDate", "assetVodEndDate", 3),
        ]
        rows = [{"idSku": "sku-1"}]

        with tempfile.TemporaryDirectory() as temp_dir:
            avails = Path(temp_dir) / "avails.csv"
            avails.write_text("NewSku,Start,FixedEndDate\nsku-1,2026-08-01,2027-08-01\n", encoding="utf-8")

            matches = apply_avails_dates(rows, fields, [avails])

        self.assertEqual(len(matches), 1)
        self.assertEqual(rows[0]["assetVodStartDate"], "2026-08-01")
        self.assertEqual(rows[0]["assetVodEndDate"], "2027-08-01")

    def test_whatson_vod_id_sku_matches_avails_alid_when_connector_missing(self) -> None:
        fields = [
            TargetField("assetNameSDVI", "assetNameSDVI", 1),
            TargetField("assetVodStartDate", "assetVodStartDate", 2),
            TargetField("assetVodEndDate", "assetVodEndDate", 3),
        ]
        rows, _ = map_records(
            [{"External reference": "NoConnectorMatch", "VOD ID SKU": "ALID-001"}],
            fields,
            load_mapping_rules(),
            validate=False,
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            avails = Path(temp_dir) / "avails.csv"
            avails.write_text("ALID,VOD Start Date,VOD End Date\nALID-001,9/1/2026,9/1/2027\n", encoding="utf-8")

            matches = apply_avails_dates(rows, fields, [avails])

        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].matched_on, "WhatsOn VOD ID SKU -> ALID")
        self.assertEqual(rows[0]["assetVodStartDate"], "2026-09-01")
        self.assertEqual(rows[0]["assetVodEndDate"], "2027-09-01")

    def test_whatson_vod_id_sku_cvp_matches_avails_alid_when_connector_missing(self) -> None:
        fields = [
            TargetField("assetNameSDVI", "assetNameSDVI", 1),
            TargetField("assetVodStartDate", "assetVodStartDate", 2),
            TargetField("assetVodEndDate", "assetVodEndDate", 3),
        ]
        rows, _ = map_records(
            [{"External reference": "NoConnectorMatch", "VOD ID SKU CVP": "S1_E1_1983719491888_476180518529"}],
            fields,
            load_mapping_rules(),
            validate=False,
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            avails = Path(temp_dir) / "avails.csv"
            avails.write_text(
                "ALID,VOD Start Date,VOD End Date\n"
                "S1_E1_1983719491888_476180518529,10/1/2026,10/1/2027\n",
                encoding="utf-8",
            )

            matches = apply_avails_dates(rows, fields, [avails])

        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].matched_on, "WhatsOn VOD ID SKU CVP -> ALID")
        self.assertEqual(rows[0]["assetVodStartDate"], "2026-10-01")
        self.assertEqual(rows[0]["assetVodEndDate"], "2027-10-01")

    def test_whatson_alid_matching_ignores_obsolete_connector_flags(self) -> None:
        fields = [
            TargetField("assetNameSDVI", "assetNameSDVI", 1),
            TargetField("assetVodStartDate", "assetVodStartDate", 2),
            TargetField("assetVodEndDate", "assetVodEndDate", 3),
        ]
        rows = [
            {
                "assetNameSDVI": "NoAvailsExternalMatch",
                "_whatson_vod_id_sku": "ALID-002",
                "_connector_match": "ConnectorRecord",
            }
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            avails = Path(temp_dir) / "avails.csv"
            avails.write_text("ALID,VOD Start Date,VOD End Date\nALID-002,9/1/2026,9/1/2027\n", encoding="utf-8")

            matches = apply_avails_dates(rows, fields, [avails])

        self.assertEqual(len(matches), 1)
        self.assertEqual(rows[0]["assetVodStartDate"], "2026-09-01")
        self.assertEqual(rows[0]["assetVodEndDate"], "2027-09-01")

    def test_input_cvp_sku_enables_avails_match(self) -> None:
        fields = [
            TargetField("assetNameSDVI", "assetNameSDVI", 1),
            TargetField("idSku_CVP", "idSku_CVP", 2),
            TargetField("assetVodStartDate", "assetVodStartDate", 3),
            TargetField("assetVodEndDate", "assetVodEndDate", 4),
        ]
        rows = [
            {
                "assetNameSDVI": "AShwAbtAnthmLghtsS01E01",
                "idSku_CVP": "S1_E1_1983719491888_476180518529",
                "assetVodStartDate": "2020-01-01",
                "assetVodEndDate": "2020-12-31",
            }
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            avails = Path(temp_dir) / "avails.csv"
            avails.write_text(
                "ContentID,VOD Start Date,VOD End Date\n"
                "S1_E1_1983719491888_476180518529,4/30/2025,4/13/2027\n",
                encoding="utf-8",
            )

            clear_avails_dates(rows, fields)
            matches = apply_avails_dates(rows, fields, [avails])

        self.assertEqual(len(matches), 1)
        self.assertEqual(rows[0]["assetVodStartDate"], "2025-04-30")
        self.assertEqual(rows[0]["assetVodEndDate"], "2027-04-13")

    def test_avails_does_not_title_match_wrong_episode(self) -> None:
        fields = [
            TargetField("assetNameSDVI", "assetNameSDVI", 1),
            TargetField("assetVodStartDate", "assetVodStartDate", 2),
            TargetField("assetVodEndDate", "assetVodEndDate", 3),
            TargetField("contentType", "contentType", 4),
            TargetField("titleVod", "titleVod", 5),
            TargetField("titleSeries", "titleSeries", 6),
            TargetField("titleEpisode", "titleEpisode", 7),
        ]
        rows = [
            {
                "assetNameSDVI": "BrdrtwnS01E13",
                "contentType": "episode",
                "titleVod": "Slave",
                "titleSeries": "Bordertown",
                "titleEpisode": "Slave",
                "assetVodStartDate": None,
                "assetVodEndDate": None,
            }
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            avails = Path(temp_dir) / "avails.csv"
            avails.write_text(
                "ExternalReference,Title,Series Title,VOD Start Date,VOD End Date\n"
                "BrdrtwnS01E03,Slave,Bordertown,4/30/2025,4/13/2027\n",
                encoding="utf-8",
            )

            matches = apply_avails_dates(rows, fields, [avails])

        self.assertEqual(matches, [])
        self.assertIsNone(rows[0]["assetVodStartDate"])
        self.assertIsNone(rows[0]["assetVodEndDate"])

    def test_avails_still_matches_episode_on_external_reference(self) -> None:
        fields = [
            TargetField("assetNameSDVI", "assetNameSDVI", 1),
            TargetField("assetVodStartDate", "assetVodStartDate", 2),
            TargetField("assetVodEndDate", "assetVodEndDate", 3),
            TargetField("contentType", "contentType", 4),
            TargetField("titleVod", "titleVod", 5),
        ]
        rows = [
            {
                "assetNameSDVI": "BrdrtwnS01E13",
                "contentType": "episode",
                "titleVod": "Slave",
                "assetVodStartDate": None,
                "assetVodEndDate": None,
            }
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            avails = Path(temp_dir) / "avails.csv"
            avails.write_text(
                "ExternalReference,Title,VOD Start Date,VOD End Date\n"
                "BrdrtwnS01E13,Slave,4/30/2025,4/13/2027\n",
                encoding="utf-8",
            )

            matches = apply_avails_dates(rows, fields, [avails])

        self.assertEqual(len(matches), 1)
        self.assertEqual(rows[0]["assetVodStartDate"], "2025-04-30")
        self.assertEqual(rows[0]["assetVodEndDate"], "2027-04-13")

    def test_avails_fills_blank_sku_fields_without_overriding_whatson_values(self) -> None:
        fields = [
            TargetField("assetNameSDVI", "assetNameSDVI", 1),
            TargetField("idSku", "idSku", 2),
            TargetField("idSku_CVP", "idSku_CVP", 3),
            TargetField("vodSeasonId (SKU)", "vodSeasonId (SKU)", 4),
            TargetField("vodSeasonId (SKU)_CVP", "vodSeasonId (SKU)_CVP", 5),
            TargetField("assetVodStartDate", "assetVodStartDate", 6),
            TargetField("assetVodEndDate", "assetVodEndDate", 7),
        ]
        rows = [
            {
                "assetNameSDVI": "SeasonOne",
                "idSku": "2439734339505",
            }
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            avails = Path(temp_dir) / "avails.csv"
            avails.write_text(
                "ExternalReference,NewSku,ContentID,Season NewSku,Season ContentID\n"
                "SeasonOne,248975a2-846f-5ad1-a24c-ecc5a0171121,M_2492850755603_547012134749,2439748163546,S1_2439748163546_540224550492\n",
                encoding="utf-8",
            )

            matches = apply_avails_dates(rows, fields, [avails])

        self.assertEqual(len(matches), 1)
        self.assertEqual(rows[0]["idSku"], "2439734339505")
        self.assertEqual(rows[0]["idSku_CVP"], "M_2492850755603_547012134749")
        self.assertEqual(rows[0]["vodSeasonId (SKU)"], "2439748163546")
        self.assertEqual(rows[0]["vodSeasonId (SKU)_CVP"], "S1_2439748163546_540224550492")

    def test_avails_maps_parent_skus_from_alt_ids_by_sku_format(self) -> None:
        fields = [
            TargetField("assetNameSDVI", "assetNameSDVI", 1),
            TargetField("vodSeasonId (SKU)_CVP", "vodSeasonId (SKU)_CVP", 2),
            TargetField("vodSeasonId (SKU)", "vodSeasonId (SKU)", 3),
            TargetField("vodSeriesId (SKU)_CVP", "vodSeriesId (SKU)_CVP", 4),
            TargetField("vodSeriesId (SKU)", "vodSeriesId (SKU)", 5),
        ]
        rows = [
            {"assetNameSDVI": "EpisodeWithCvpParentIds"},
            {"assetNameSDVI": "EpisodeWithNumericParentIds"},
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            avails = Path(temp_dir) / "avails.csv"
            avails.write_text(
                "\n".join(
                    [
                        "ExternalReference,SeasonAltID,SeriesAltID",
                        "EpisodeWithCvpParentIds,S1_1974815299532_473858598666,S_1974776387798_473858086556",
                        "EpisodeWithNumericParentIds,3fbd40b5-4d78-5658-81c9-127790f54d25,1974776387798",
                    ]
                ),
                encoding="utf-8",
            )

            matches = apply_avails_dates(rows, fields, [avails])

        self.assertEqual(len(matches), 2)
        self.assertEqual(rows[0]["vodSeasonId (SKU)_CVP"], "S1_1974815299532_473858598666")
        self.assertNotIn("vodSeasonId (SKU)", rows[0])
        self.assertEqual(rows[0]["vodSeriesId (SKU)_CVP"], "S_1974776387798_473858086556")
        self.assertNotIn("vodSeriesId (SKU)", rows[0])
        self.assertEqual(rows[1]["vodSeasonId (SKU)"], "3fbd40b5-4d78-5658-81c9-127790f54d25")
        self.assertNotIn("vodSeasonId (SKU)_CVP", rows[1])
        self.assertEqual(rows[1]["vodSeriesId (SKU)"], "1974776387798")
        self.assertNotIn("vodSeriesId (SKU)_CVP", rows[1])

    def test_avails_warns_when_parent_skus_disagree_with_whatson_logic(self) -> None:
        fields = [
            TargetField("assetNameSDVI", "assetNameSDVI", 1),
            TargetField("vodSeriesId (SKU)", "vodSeriesId (SKU)", 2),
        ]
        rows = [
            {
                "assetNameSDVI": "EpisodeWithConflictingParent",
                "vodSeriesId (SKU)": "1111111111111",
                "_source_file": "whatson.xlsx",
                "_source_row": 4,
            }
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            avails = Path(temp_dir) / "avails.csv"
            avails.write_text(
                "ExternalReference,SeriesAltID\nEpisodeWithConflictingParent,2222222222222\n",
                encoding="utf-8",
            )

            matches = apply_avails_dates(rows, fields, [avails])

        warnings = validate_avails_parent_sku_conflicts(rows)

        self.assertEqual(matches, [])
        self.assertEqual(rows[0]["vodSeriesId (SKU)"], "1111111111111")
        self.assertEqual(len(warnings), 1)
        self.assertEqual(warnings[0].field, "vodSeriesId (SKU)")
        self.assertEqual(warnings[0].message, "Parent Skus from WhatsON and Avails do not match")

    def test_avails_rejects_invalid_sku_shapes_and_retailer_ids(self) -> None:
        fields = [
            TargetField("assetNameSDVI", "assetNameSDVI", 1),
            TargetField("idSku_CVP", "idSku_CVP", 2),
            TargetField("vodSeriesId (SKU)", "vodSeriesId (SKU)", 3),
            TargetField("vodSeriesId (SKU)_CVP", "vodSeriesId (SKU)_CVP", 4),
        ]
        rows = [{"assetNameSDVI": "SeriesOne"}]

        with tempfile.TemporaryDirectory() as temp_dir:
            avails = Path(temp_dir) / "avails.csv"
            avails.write_text(
                "ExternalReference,ContentID,Retailer Series ID,Series ContentID\n"
                "SeriesOne,SH059862240000,retailer-series-id,SH059862240000\n",
                encoding="utf-8",
            )

            matches = apply_avails_dates(rows, fields, [avails])

        self.assertEqual(matches, [])
        self.assertNotIn("idSku_CVP", rows[0])
        self.assertNotIn("vodSeriesId (SKU)", rows[0])
        self.assertNotIn("vodSeriesId (SKU)_CVP", rows[0])

    def test_avails_no_match_leaves_existing_dates_alone(self) -> None:
        fields = [
            TargetField("assetNameSDVI", "assetNameSDVI", 1),
            TargetField("assetVodStartDate", "assetVodStartDate", 2),
            TargetField("assetVodEndDate", "assetVodEndDate", 3),
        ]
        rows = [{"assetNameSDVI": "MOV123", "assetVodStartDate": "2026-01-01"}]

        with tempfile.TemporaryDirectory() as temp_dir:
            avails = Path(temp_dir) / "avails.csv"
            avails.write_text(
                "ExternalReference,VOD Start Date,VOD End Date\nOTHER,7/1/2026,7/1/2027\n",
                encoding="utf-8",
            )

            matches = apply_avails_dates(rows, fields, [avails])

        self.assertEqual(matches, [])
        self.assertEqual(rows[0]["assetVodStartDate"], "2026-01-01")
        self.assertNotIn("assetVodEndDate", rows[0])

    def test_avails_episode_dates_roll_up_to_series_and_season_parent_rows(self) -> None:
        fields = [
            TargetField("assetNameSDVI", "assetNameSDVI", 1),
            TargetField("assetVodStartDate", "assetVodStartDate", 2),
            TargetField("assetVodEndDate", "assetVodEndDate", 3),
            TargetField("contentType", "contentType", 4),
            TargetField("titleVod", "titleVod", 5),
            TargetField("titleSeries", "titleSeries", 6),
            TargetField("seasonNumber", "seasonNumber", 7),
        ]
        rows = [
            {
                "assetNameSDVI": "CrsrdSprngs",
                "contentType": "series",
                "titleVod": "Crossroad Springs (Series Placeholder)",
                "titleSeries": "Crossroad Springs",
                "assetVodStartDate": "2026-01-01",
                "assetVodEndDate": "2026-12-31",
            },
            {
                "assetNameSDVI": "CrsrdSprngsS01",
                "contentType": "season",
                "titleVod": "Crossroad Springs (Season 1 Placeholder)",
                "titleSeries": "Crossroad Springs",
                "seasonNumber": 1,
            },
            {
                "assetNameSDVI": "CrsrdSprngsS02",
                "contentType": "season",
                "titleVod": "Crossroad Springs (Season 2 Placeholder)",
                "titleSeries": "Crossroad Springs",
                "seasonNumber": 2,
            },
            {
                "assetNameSDVI": "CrsrdSprngsS01E01",
                "contentType": "episode",
                "titleSeries": "Crossroad Springs",
                "titleVod": "A Turn in the Road",
                "seasonNumber": 1,
            },
            {
                "assetNameSDVI": "CrsrdSprngsS01E02",
                "contentType": "episode",
                "titleSeries": "Crossroad Springs",
                "titleVod": "Storm on the Horizon",
                "seasonNumber": 1,
            },
            {
                "assetNameSDVI": "CrsrdSprngsS02E01",
                "contentType": "episode",
                "titleSeries": "Crossroad Springs",
                "titleVod": "New Roads",
                "seasonNumber": 2,
            },
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            avails = Path(temp_dir) / "avails.csv"
            avails.write_text(
                "\n".join(
                    [
                        "ExternalReference,VOD Start Date,VOD End Date",
                        "CrsrdSprngsS01E01,8/10/2026,8/10/2027",
                        "CrsrdSprngsS01E02,8/1/2026,8/1/2027",
                        "CrsrdSprngsS02E01,9/1/2026,9/1/2027",
                    ]
                ),
                encoding="utf-8",
            )

            matches = apply_avails_dates(rows, fields, [avails])

        self.assertEqual(len(matches), 6)
        series = rows[0]
        season_1 = rows[1]
        season_2 = rows[2]
        self.assertEqual(series["assetVodStartDate"], "2026-08-01")
        self.assertEqual(series["assetVodEndDate"], "2027-08-01")
        self.assertEqual(season_1["assetVodStartDate"], "2026-08-01")
        self.assertEqual(season_1["assetVodEndDate"], "2027-08-01")
        self.assertEqual(season_2["assetVodStartDate"], "2026-09-01")
        self.assertEqual(season_2["assetVodEndDate"], "2027-09-01")

    def test_avails_maps_retailer_ids_from_movie_and_tv_tabs_to_id_tms(self) -> None:
        fields = [
            TargetField("assetNameSDVI", "assetNameSDVI", 1),
            TargetField("contentType", "contentType", 2),
            TargetField("titleSeries", "titleSeries", 3),
            TargetField("idSku_CVP", "idSku_CVP", 4),
            TargetField("idTMS", "idTMS", 5),
            TargetField("idTMS_series", "idTMS_series", 6),
        ]
        rows = [
            {"assetNameSDVI": "MovieAlias", "contentType": "movie", "idTMS_series": "SHOULD-STAY-SERIES-ONLY"},
            {"assetNameSDVI": "EpisodeAlias", "contentType": "episode"},
            {"titleSeries": "Series Alias", "contentType": "series", "idSku_CVP": "S_2439734339505_540224550485"},
            {"titleSeries": "Series Alias", "contentType": "season", "idSku_CVP": "S1_2439748163546_540224550492"},
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            avails = Path(temp_dir) / "avails.xlsx"
            workbook = Workbook()
            movies = workbook.active
            movies.title = "Movies"
            movies.append(["Avail", "AvailMetadata", "AvailMetadata", "AvailTrans"])
            movies.append(["TitleInternalAlias", "WorkType", "RetailerID1", "ContentID"])
            movies.append(["//REQ", "//REQ", "//Opt", "//REQ"])
            movies.append(["MovieAlias", "Movie", "MV-MOVIE-001", "M_2452870723619_542521894607"])
            tv = workbook.create_sheet("TV")
            tv.append(
                [
                    "AvailMetadata",
                    "AvailMetadata",
                    "AvailMetadata",
                    "AvailMetadata",
                    "AvailMetadata",
                    "AvailMetadata",
                    "AvailTrans",
                ]
            )
            tv.append(
                [
                    "SeriesTitleInternalAlias",
                    "EpisodeTitleInternalAlias",
                    "WorkType",
                    "RetailerSeriesID",
                    "RetailerEpisodeID1",
                    "EpisodeContentID",
                    "SeriesContentID",
                ]
            )
            tv.append(["//REQ", "//REQ", "//REQ", "//Opt", "//Opt", "//REQ", "//REQ"])
            tv.append(
                [
                    "Series Alias",
                    "EpisodeAlias",
                    "Episode",
                    "SH-SERIES-001",
                    "EP-EPISODE-001",
                    "S1_E1_2439753283514_540225062550",
                    "S_2439734339505_540224550485",
                ]
            )
            workbook.save(avails)

            matches = apply_avails_dates(rows, fields, [avails])

        self.assertEqual(len(matches), 3)
        self.assertEqual(rows[0]["idTMS"], "MV-MOVIE-001")
        self.assertEqual(rows[0]["idTMS_series"], "SHOULD-STAY-SERIES-ONLY")
        self.assertEqual(rows[1]["idTMS"], "EP-EPISODE-001")
        self.assertEqual(rows[1]["idTMS_series"], "SH-SERIES-001")
        self.assertEqual(rows[1]["idSku_CVP"], "S1_E1_2439753283514_540225062550")
        self.assertEqual(rows[2]["idTMS"], "SH-SERIES-001")
        self.assertEqual(rows[2]["idTMS_series"], "SH-SERIES-001")
        self.assertNotIn("idTMS", rows[3])

    def test_series_parent_rollup_uses_tv_retailer_series_id_but_season_has_no_id_tms(self) -> None:
        fields = [
            TargetField("assetNameSDVI", "assetNameSDVI", 1),
            TargetField("contentType", "contentType", 2),
            TargetField("titleVod", "titleVod", 3),
            TargetField("titleSeries", "titleSeries", 4),
            TargetField("seasonNumber", "seasonNumber", 5),
            TargetField("idTMS", "idTMS", 6),
            TargetField("idTMS_series", "idTMS_series", 7),
        ]
        rows = [
            {"assetNameSDVI": "SeriesAlias", "contentType": "series", "titleSeries": "Series Alias"},
            {"assetNameSDVI": "SeriesAliasS01", "contentType": "season", "titleSeries": "Series Alias", "seasonNumber": 1},
            {
                "assetNameSDVI": "EpisodeAlias",
                "contentType": "episode",
                "titleSeries": "Series Alias",
                "titleVod": "Episode Alias",
                "seasonNumber": 1,
            },
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            avails = Path(temp_dir) / "avails.xlsx"
            workbook = Workbook()
            tv = workbook.active
            tv.title = "TV"
            tv.append(["AvailMetadata", "AvailMetadata", "AvailMetadata", "AvailMetadata"])
            tv.append(["SeriesTitleInternalAlias", "EpisodeTitleInternalAlias", "RetailerSeriesID", "RetailerEpisodeID1"])
            tv.append(["//REQ", "//REQ", "//Opt", "//Opt"])
            tv.append(["Series Alias", "EpisodeAlias", "SH-SERIES-ROLLUP", "EP-EPISODE-ROLLUP"])
            workbook.save(avails)

            matches = apply_avails_dates(rows, fields, [avails])

        self.assertEqual(len(matches), 3)
        self.assertEqual(rows[0]["idTMS"], "SH-SERIES-ROLLUP")
        self.assertEqual(rows[0]["idTMS_series"], "SH-SERIES-ROLLUP")
        self.assertNotIn("idTMS", rows[1])
        self.assertEqual(rows[2]["idTMS"], "EP-EPISODE-ROLLUP")
        self.assertEqual(rows[2]["idTMS_series"], "SH-SERIES-ROLLUP")
