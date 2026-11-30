from __future__ import annotations

import sys
from pathlib import Path
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rally_connect_input_csv_maker.mapper import (
    MappingRules,
    TargetField,
    apply_premiere_year_fallback,
    load_mapping_rules,
    map_records,
)
from rally_connect_input_csv_maker.parent_rows import ensure_episode_parent_rows, normalize_parent_rows
from rally_connect_input_csv_maker.schema import ENDPOINT_FIELDS


class ParentRowsTests(TestCase):
    def test_episodes_use_whatson_parent_vod_id_skus_for_series_and_season_ids(self) -> None:
        fields = [
            TargetField("contentType", "contentType", 1),
            TargetField("titleVod", "titleVod", 2),
            TargetField("titleSeries", "titleSeries", 3),
            TargetField("seasonNumber", "seasonNumber", 4),
            TargetField("episodeAirOrder", "episodeAirOrder", 5),
            TargetField("idSku", "idSku", 6),
            TargetField("vodSeriesId (SKU)", "vodSeriesId (SKU)", 7),
            TargetField("vodSeasonId (SKU)", "vodSeasonId (SKU)", 8),
        ]
        rows, _ = map_records(
            [
                {
                    "Content type": "Parent Series",
                    "Title": "County Rescue",
                    "VOD ID SKU": "1111111111111",
                },
                {
                    "Content type": "Series",
                    "Title": "County Rescue Season 3",
                    "Parent series": "County Rescue",
                    "Season": 3,
                    "VOD ID SKU": "2222222222222",
                },
                {
                    "Content type": "Episode",
                    "Title": "The Test",
                    "Parent series": "County Rescue",
                    "Season": 3,
                    "Episode #": 5,
                },
            ],
            fields,
            load_mapping_rules(),
            validate=False,
        )

        output, warnings = ensure_episode_parent_rows(rows, fields, load_mapping_rules())

        self.assertEqual(warnings, [])
        episode = next(row for row in output if row["contentType"] == "episode")
        season = next(row for row in output if row["contentType"] == "season")
        series = next(row for row in output if row["contentType"] == "series")
        self.assertEqual(episode["vodSeriesId (SKU)"], "1111111111111")
        self.assertEqual(episode["vodSeasonId (SKU)"], "2222222222222")
        self.assertEqual(season["vodSeriesId (SKU)"], "1111111111111")
        self.assertEqual(season["vodSeasonId (SKU)"], "2222222222222")
        self.assertEqual(series["vodSeriesId (SKU)"], "1111111111111")

    def test_conflicting_parent_vod_id_skus_do_not_fill_child_sku_fields(self) -> None:
        fields = [
            TargetField("contentType", "contentType", 1),
            TargetField("titleVod", "titleVod", 2),
            TargetField("titleSeries", "titleSeries", 3),
            TargetField("seasonNumber", "seasonNumber", 4),
            TargetField("idSku", "idSku", 5),
            TargetField("vodSeriesId (SKU)", "vodSeriesId (SKU)", 6),
        ]
        rows = [
            {
                "contentType": "series",
                "titleVod": "County Rescue",
                "titleSeries": "County Rescue",
                "idSku": "1111111111111",
            },
            {
                "contentType": "series",
                "titleVod": "County Rescue",
                "titleSeries": "County Rescue",
                "idSku": "9999999999999",
            },
            {
                "contentType": "episode",
                "titleVod": "The Test",
                "titleSeries": "County Rescue",
                "seasonNumber": 3,
            },
        ]

        normalize_parent_rows(rows, fields)

        episode = next(row for row in rows if row["contentType"] == "episode")
        self.assertIsNone(episode.get("vodSeriesId (SKU)"))

    def test_adds_missing_series_and_season_rows_for_episodes(self) -> None:
        fields = [
            TargetField("assetNameSDVI", "assetNameSDVI", 1),
            TargetField("Grandfathered", "Grandfathered", 2),
            TargetField("contentType", "contentType", 3),
            TargetField("titleVod", "titleVod", 4),
            TargetField("titleSeries", "titleSeries", 5),
            TargetField("titleEpisode", "titleEpisode", 6),
            TargetField("seasonNumber", "seasonNumber", 7),
            TargetField("episodeAirOrder", "episodeAirOrder", 8),
            TargetField("vodSeriesId (SKU)", "vodSeriesId (SKU)", 9),
            TargetField("vodSeriesId (SKU)_CVP", "vodSeriesId (SKU)_CVP", 10),
            TargetField("vodSeasonId (SKU)", "vodSeasonId (SKU)", 11),
            TargetField("vodSeasonId (SKU)_CVP", "vodSeasonId (SKU)_CVP", 12),
            TargetField("idSku", "idSku", 13),
            TargetField("idSku_CVP", "idSku_CVP", 14),
        ]
        rows = [
            {
                "assetNameSDVI": "CrsrdSprngsS01E01",
                "contentType": "episode",
                "titleVod": "Return to Crossroad Springs",
                "titleSeries": "Crossroad Springs",
                "titleEpisode": "Return to Crossroad Springs",
                "seasonNumber": 1,
                "episodeAirOrder": 1,
                "vodSeriesId (SKU)": "2439734339505",
                "vodSeriesId (SKU)_CVP": "S_2439734339505_540224550485",
                "vodSeasonId (SKU)": "2439748163546",
                "vodSeasonId (SKU)_CVP": "S1_2439748163546_540224550492",
            }
        ]

        output, warnings = ensure_episode_parent_rows(rows, fields, load_mapping_rules())

        self.assertEqual(len(output), 3)
        self.assertEqual({row["contentType"] for row in output}, {"episode", "season", "series"})
        series = next(row for row in output if row["contentType"] == "series")
        season = next(row for row in output if row["contentType"] == "season")
        self.assertEqual(series["assetNameSDVI"], "CrsrdSprngs")
        self.assertEqual(series["titleVod"], "Crossroad Springs")
        self.assertEqual(series["titleSeries"], "Crossroad Springs")
        self.assertEqual(series["idSku"], "2439734339505")
        self.assertEqual(series["idSku_CVP"], "S_2439734339505_540224550485")
        self.assertEqual(series["vodSeriesId (SKU)"], "2439734339505")
        self.assertEqual(series["vodSeriesId (SKU)_CVP"], "S_2439734339505_540224550485")
        self.assertEqual(season["assetNameSDVI"], "CrsrdSprngsS01")
        self.assertEqual(season["titleVod"], "Crossroad Springs Season 1")
        self.assertEqual(season["titleSeries"], "Crossroad Springs")
        self.assertEqual(season["idSku"], "2439748163546")
        self.assertEqual(season["idSku_CVP"], "S1_2439748163546_540224550492")
        self.assertEqual(season["vodSeasonId (SKU)"], "2439748163546")
        self.assertEqual(season["vodSeasonId (SKU)_CVP"], "S1_2439748163546_540224550492")
        self.assertEqual({warning.field for warning in warnings}, {"parentSeries", "parentSeason"})

    def test_parent_rows_refresh_blank_premiere_year_before_final_date_fallback(self) -> None:
        fields = [
            TargetField("contentType", "contentType", 1),
            TargetField("titleVod", "titleVod", 2),
            TargetField("titleSeries", "titleSeries", 3),
            TargetField("seasonNumber", "seasonNumber", 4),
            TargetField("premiereDate", "premiereDate", 5),
            TargetField("premiereYear", "premiereYear", 6),
        ]
        rows = [
            {
                "contentType": "series",
                "titleVod": "Crossroad Springs",
                "titleSeries": "Crossroad Springs",
                "premiereDate": None,
                "premiereYear": None,
            },
            {
                "contentType": "episode",
                "titleVod": "Return to Crossroad Springs",
                "titleSeries": "Crossroad Springs",
                "seasonNumber": 1,
                "premiereDate": None,
                "premiereYear": 2024,
            },
        ]

        normalize_parent_rows(rows, fields)
        applied = apply_premiere_year_fallback(rows, fields)

        self.assertEqual(applied, 2)
        self.assertEqual(rows[0]["premiereYear"], 2024)
        self.assertEqual(rows[0]["premiereDate"], "2024-01-01")

    def test_existing_parent_rows_mirror_own_skus_to_parent_sku_columns_and_clear_season_tms(self) -> None:
        fields = [
            TargetField("contentType", "contentType", 1),
            TargetField("titleVod", "titleVod", 2),
            TargetField("titleSeries", "titleSeries", 3),
            TargetField("seasonNumber", "seasonNumber", 4),
            TargetField("idSku", "idSku", 5),
            TargetField("idSku_CVP", "idSku_CVP", 6),
            TargetField("vodSeriesId (SKU)", "vodSeriesId (SKU)", 7),
            TargetField("vodSeriesId (SKU)_CVP", "vodSeriesId (SKU)_CVP", 8),
            TargetField("vodSeasonId (SKU)", "vodSeasonId (SKU)", 9),
            TargetField("vodSeasonId (SKU)_CVP", "vodSeasonId (SKU)_CVP", 10),
            TargetField("idTMS", "idTMS", 11),
        ]
        rows = [
            {
                "contentType": "series",
                "titleVod": "Crossroad Springs",
                "titleSeries": "Crossroad Springs",
                "idSku": "2439734339505",
                "idSku_CVP": "S_2439734339505_540224550485",
                "vodSeasonId (SKU)": "2439748163546",
                "vodSeasonId (SKU)_CVP": "S1_2439748163546_540224550492",
            },
            {
                "contentType": "season",
                "titleVod": "Crossroad Springs Season 1",
                "titleSeries": "Crossroad Springs",
                "seasonNumber": 1,
                "idSku": "2439748163546",
                "idSku_CVP": "S1_2439748163546_540224550492",
                "idTMS": "SHOULD-BE-CLEARED",
            },
        ]

        output, warnings = ensure_episode_parent_rows(rows, fields, load_mapping_rules())

        self.assertEqual(warnings, [])
        series = output[0]
        season = output[1]
        self.assertEqual(series["vodSeriesId (SKU)"], "2439734339505")
        self.assertEqual(series["vodSeriesId (SKU)_CVP"], "S_2439734339505_540224550485")
        self.assertIsNone(series["vodSeasonId (SKU)"])
        self.assertIsNone(series["vodSeasonId (SKU)_CVP"])
        self.assertEqual(season["vodSeasonId (SKU)"], "2439748163546")
        self.assertEqual(season["vodSeasonId (SKU)_CVP"], "S1_2439748163546_540224550492")
        self.assertIsNone(season["idTMS"])

    def test_series_rows_never_keep_season_sku_fields(self) -> None:
        fields = [
            TargetField("contentType", "contentType", 1),
            TargetField("titleVod", "titleVod", 2),
            TargetField("titleSeries", "titleSeries", 3),
            TargetField("vodSeriesId (SKU)", "vodSeriesId (SKU)", 4),
            TargetField("vodSeriesId (SKU)_CVP", "vodSeriesId (SKU)_CVP", 5),
            TargetField("vodSeasonId (SKU)", "vodSeasonId (SKU)", 6),
            TargetField("vodSeasonId (SKU)_CVP", "vodSeasonId (SKU)_CVP", 7),
        ]
        rows = [
            {
                "contentType": "series",
                "titleVod": "Crossroad Springs",
                "titleSeries": "Crossroad Springs",
                "vodSeriesId (SKU)": "2439734339505",
                "vodSeriesId (SKU)_CVP": "S_2439734339505_540224550485",
                "vodSeasonId (SKU)": "2439748163546",
                "vodSeasonId (SKU)_CVP": "S1_2439748163546_540224550492",
            }
        ]

        normalize_parent_rows(rows, fields)

        self.assertEqual(rows[0]["vodSeriesId (SKU)"], "2439734339505")
        self.assertEqual(rows[0]["vodSeriesId (SKU)_CVP"], "S_2439734339505_540224550485")
        self.assertIsNone(rows[0]["vodSeasonId (SKU)"])
        self.assertIsNone(rows[0]["vodSeasonId (SKU)_CVP"])

    def test_movie_rows_never_keep_season_or_series_descriptions_from_program_input(self) -> None:
        fields = [
            TargetField("contentType", "contentType", 1),
            TargetField("titleVod", "titleVod", 2),
            TargetField("descriptionShort", "descriptionShort", 3),
            TargetField("descriptionSeason", "descriptionSeason", 4),
            TargetField("descriptionSeries", "descriptionSeries", 5),
        ]

        rows, _ = map_records(
            [
                {
                    "Content type": "Program",
                    "Title": "A Wisconsin Christmas Pie",
                    "Listing Description": "Movie listing copy",
                    "Short description": "Source short copy that should not remain in parent description fields.",
                    "Additional Description 2": "Season-only description should not remain on movies.",
                }
            ],
            fields,
            load_mapping_rules(),
            validate=False,
        )

        normalize_parent_rows(rows, fields)

        self.assertEqual(rows[0]["contentType"], "movie")
        self.assertEqual(rows[0]["descriptionShort"], "Movie listing copy")
        self.assertIsNone(rows[0]["descriptionSeason"])
        self.assertIsNone(rows[0]["descriptionSeries"])

    def test_generated_parent_rows_do_not_copy_or_default_endpoint_outputs(self) -> None:
        fields = [
            TargetField("assetNameSDVI", "assetNameSDVI", 1),
            TargetField("contentType", "contentType", 2),
            TargetField("titleVod", "titleVod", 3),
            TargetField("titleSeries", "titleSeries", 4),
            TargetField("seasonNumber", "seasonNumber", 5),
            *[
                TargetField(header, header, index)
                for index, header in enumerate(sorted(ENDPOINT_FIELDS), start=6)
            ],
        ]
        rows = [
            {
                "assetNameSDVI": "CrsrdSprngsS01E01",
                "contentType": "episode",
                "titleVod": "Return to Crossroad Springs",
                "titleSeries": "Crossroad Springs",
                "seasonNumber": 1,
                **{header: "Full Delivery" for header in ENDPOINT_FIELDS},
            }
        ]
        rules = MappingRules(
            fields={},
            defaults={header: "Full Delivery" for header in ENDPOINT_FIELDS},
            required_fields=[],
        )

        output, _ = ensure_episode_parent_rows(rows, fields, rules)

        parent_rows = [row for row in output if row["contentType"] in {"series", "season"}]
        self.assertEqual(len(parent_rows), 2)
        for parent in parent_rows:
            for header in ENDPOINT_FIELDS:
                self.assertIsNone(parent[header])
