from __future__ import annotations

import sys
import tempfile
from pathlib import Path
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rally_connect_input_csv_maker.mapper import TargetField, load_mapping_rules, map_records
from rally_connect_input_csv_maker.metadata_smart_sheet import (
    apply_metadata_smart_sheet,
    load_metadata_smart_sheet_store,
)


class MetadataSmartSheetTests(TestCase):
    def test_podcast_children_match_after_whats_on_episode_99(self) -> None:
        fields = _fields(["assetNameSDVI", "contentType", "idSku", "vodSeriesId (SKU)",
                          "seasonNumber", "episodeAirOrder", "descriptionShort"])
        parent_sku = "471f70d2-daaf-50c0-b0e4-dd705debecf4"
        records = [{"External reference": "Show", "Content type": "Parent series", "VOD ID SKU": parent_sku}]
        for episode in (99, 100, 101, 144):
            records.append({"External reference": f"ShowS01E{episode}", "Content type": "Episode",
                            "Season": 1, "Episode #": f"1{episode}", "series newsku": parent_sku})
        rows, _ = map_records(records, fields, load_mapping_rules(), validate=False)
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "metadata.csv"
            source.write_text(
                "Type,New SKU,Title,Series,Season,Episode,Short Description [110 Characters]\n"
                f"PODCAST,{parent_sku},Show,Show,,,Parent\n"
                + "".join(f"EPISODE,,Episode {episode},Show,1,{episode},Exact episode {episode}\n" for episode in (99, 100, 101, 144)),
                encoding="utf-8",
            )
            matches = apply_metadata_smart_sheet(rows, fields, load_metadata_smart_sheet_store([source]))
        self.assertEqual(len(matches), 5)
        for row, episode in zip(rows[1:], (99, 100, 101, 144)):
            self.assertEqual(row["episodeAirOrder"], episode)
            self.assertEqual(row["descriptionShort"], f"Exact episode {episode}")

    def test_external_id_match_overwrites_only_allowed_fields(self) -> None:
        fields = _fields(
            [
                "assetNameSDVI",
                "contentType",
                "titleVod",
                "idSku",
                "descriptionLong",
                "descriptionMedium",
                "descriptionShort",
                "studio",
                "productionCompany",
                "countryOrigin",
                "actorName1",
                "actorOrder1",
                "actorName2",
                "actorOrder2",
                "director1",
                "director2",
                "producer1",
                "producer2",
                "writer1",
                "writer2",
                "genreMain",
                "genreSub1",
                "genreSub2",
                "premiereDate",
                "premiereYear",
                "productionYear",
                "ratingTV",
                "rightsDRMrequired",
                "titleKeywords",
            ]
        )
        rows = [
            {
                "assetNameSDVI": "M_movie_provider",
                "contentType": "movie",
                "titleVod": "Original Title",
                "idSku": "1111111111111",
                "descriptionShort": "Old short",
                "actorName1": "Old Actor",
                "actorName2": "Old Actor 2",
                "genreMain": "Old Genre",
                "ratingTV": "tv-g",
                "rightsDRMrequired": None,
            }
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            smart_sheet = Path(temp_dir) / "metadata.csv"
            smart_sheet.write_text(
                "External ID (Generated),New SKU,Type,Title,Provider,Short Description [110 Characters],"
                "Genre,Key Words,Actors,Writers,Directors,Producers,Narrator,Global Premiere Date,Rating,Country of Origin,DRM Protected\n"
                'M_movie_provider,2439734339505,MOVIE,Smart Title,Smart Provider,Smart short,'
                '"Drama, Family","Faith, Family","Actor One, Actor Two","Writer One, Writer Two",'
                '"Director One, Director Two","Producer One, Producer Two",Narrator One,7/1/2026,PG,United States,Yes\n',
                encoding="utf-8",
            )

            matches = apply_metadata_smart_sheet(rows, fields, load_metadata_smart_sheet_store([smart_sheet]))

        row = rows[0]
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].matched_on, "External ID -> assetNameSDVI")
        self.assertEqual(row["titleVod"], "Original Title")
        self.assertEqual(row["contentType"], "movie")
        self.assertEqual(row["idSku"], "2439734339505")
        self.assertEqual(row["descriptionLong"], "Smart short")
        self.assertEqual(row["descriptionMedium"], "Smart short")
        self.assertEqual(row["descriptionShort"], "Smart short")
        self.assertEqual(row["studio"], "Smart Provider")
        self.assertEqual(row["productionCompany"], "Smart Provider")
        self.assertEqual(row["countryOrigin"], "US")
        self.assertEqual(row["actorName1"], "Actor One")
        self.assertEqual(row["actorOrder1"], 1)
        self.assertEqual(row["actorName2"], "Actor Two")
        self.assertEqual(row["director1"], "Director One")
        self.assertEqual(row["director2"], "Director Two")
        self.assertEqual(row["producer1"], "Producer One")
        self.assertEqual(row["producer2"], "Producer Two")
        self.assertEqual(row["writer1"], "Writer One")
        self.assertEqual(row["writer2"], "Writer Two")
        self.assertEqual(row["genreMain"], "Drama")
        self.assertEqual(row["genreSub1"], "Family")
        self.assertEqual(row["premiereDate"], "2026-07-01")
        self.assertEqual(row["premiereYear"], 2026)
        self.assertEqual(row["productionYear"], 2026)
        self.assertEqual(row["ratingTV"], "tv-pg")
        self.assertTrue(row["rightsDRMrequired"])
        self.assertEqual(row["titleKeywords"], "Faith; Family")

    def test_new_sku_can_match_idsku(self) -> None:
        fields = _fields(["idSku", "descriptionShort"])
        rows = [{"idSku": "2439734339505", "descriptionShort": "Old"}]

        with tempfile.TemporaryDirectory() as temp_dir:
            smart_sheet = Path(temp_dir) / "metadata.csv"
            smart_sheet.write_text(
                "New SKU,Short Description [110 Characters]\n2439734339505,New from SKU\n",
                encoding="utf-8",
            )

            matches = apply_metadata_smart_sheet(rows, fields, load_metadata_smart_sheet_store([smart_sheet]))

        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].matched_on, "New SKU -> idSku")
        self.assertEqual(rows[0]["descriptionShort"], "New from SKU")

    def test_invalid_global_premiere_date_is_not_copied(self) -> None:
        fields = _fields(["assetNameSDVI", "premiereDate", "premiereYear", "productionYear"])
        rows = [{"assetNameSDVI": "M_movie_provider", "premiereDate": None}]

        with tempfile.TemporaryDirectory() as temp_dir:
            smart_sheet = Path(temp_dir) / "metadata.csv"
            smart_sheet.write_text(
                "External ID (Generated),Global Premiere Date\n"
                "M_movie_provider,Premiere TBD\n",
                encoding="utf-8",
            )

            matches = apply_metadata_smart_sheet(rows, fields, load_metadata_smart_sheet_store([smart_sheet]))

        self.assertEqual(len(matches), 1)
        self.assertIsNone(rows[0]["premiereDate"])
        self.assertNotIn("premiereYear", rows[0])
        self.assertNotIn("productionYear", rows[0])

    def test_matched_series_allows_child_season_and_episode_matching(self) -> None:
        fields = _fields(
            [
                "assetNameSDVI",
                "contentType",
                "titleVod",
                "titleSeries",
                "seasonNumber",
                "episodeAirOrder",
                "descriptionShort",
                "descriptionSeason",
                "descriptionSeries",
                "actorName1",
                "actorOrder1",
            ]
        )
        rows = [
            {"assetNameSDVI": "S_show_provider", "contentType": "series", "titleVod": "Show", "titleSeries": "Show"},
            {"contentType": "season", "titleVod": "Show Season 1", "titleSeries": "Show", "seasonNumber": 1},
            {
                "contentType": "episode",
                "titleVod": "Episode 2",
                "titleSeries": "Show",
                "seasonNumber": 1,
                "episodeAirOrder": 2,
            },
            {
                "contentType": "episode",
                "titleVod": "Episode 3",
                "titleSeries": "Show",
                "seasonNumber": 1,
                "episodeAirOrder": 3,
            },
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            smart_sheet = Path(temp_dir) / "metadata.csv"
            smart_sheet.write_text(
                "Type,Title,Series,Season,Episode,External ID (Generated),Short Description [110 Characters],Actors\n"
                "TVSHOW,Show,Show,,,S_show_provider,Series short,\n"
                "SEASON,Show Season 1,Show,1,,S_show_provider_S1,Season short,\n"
                "EPISODE,Episode 2,Show,1,2,S_show_provider_S1_E2,Episode short,Episode Actor\n",
                encoding="utf-8",
            )

            matches = apply_metadata_smart_sheet(rows, fields, load_metadata_smart_sheet_store([smart_sheet]))

        self.assertEqual(
            [match.matched_on for match in matches],
            [
                "External ID -> assetNameSDVI",
                "Matched parent series + Season",
                "Matched parent series + Season/Episode",
            ],
        )
        self.assertEqual(rows[0]["descriptionShort"], "Series short")
        self.assertEqual(rows[1]["descriptionShort"], "Season short")
        self.assertEqual(rows[1]["descriptionSeries"], "Series short")
        self.assertEqual(rows[2]["descriptionShort"], "Episode short")
        self.assertEqual(rows[2]["descriptionSeason"], "Season short")
        self.assertEqual(rows[2]["descriptionSeries"], "Series short")
        self.assertEqual(rows[2]["actorName1"], "Episode Actor")
        self.assertEqual(rows[2]["actorOrder1"], 1)
        self.assertIsNone(rows[3].get("descriptionShort"))

    def test_duplicate_external_ids_are_not_matched(self) -> None:
        fields = _fields(["assetNameSDVI", "descriptionShort"])
        rows = [{"assetNameSDVI": "DUPLICATE", "descriptionShort": "Old"}]

        with tempfile.TemporaryDirectory() as temp_dir:
            smart_sheet = Path(temp_dir) / "metadata.csv"
            smart_sheet.write_text(
                "External ID (Generated),Short Description [110 Characters]\n"
                "DUPLICATE,First\n"
                "DUPLICATE,Second\n",
                encoding="utf-8",
            )

            matches = apply_metadata_smart_sheet(rows, fields, load_metadata_smart_sheet_store([smart_sheet]))

        self.assertEqual(matches, [])
        self.assertEqual(rows[0]["descriptionShort"], "Old")

    def test_drm_protected_yes_sets_true_and_no_or_blank_clear_value(self) -> None:
        fields = _fields(["assetNameSDVI", "rightsDRMrequired"])
        rows = [
            {"assetNameSDVI": "A", "rightsDRMrequired": None},
            {"assetNameSDVI": "B", "rightsDRMrequired": True},
            {"assetNameSDVI": "C", "rightsDRMrequired": True},
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            smart_sheet = Path(temp_dir) / "metadata.csv"
            smart_sheet.write_text(
                "External ID (Generated),DRM Protected\n"
                "A,Yes\n"
                "B,No\n"
                "C,\n",
                encoding="utf-8",
            )

            matches = apply_metadata_smart_sheet(rows, fields, load_metadata_smart_sheet_store([smart_sheet]))

        self.assertEqual(len(matches), 3)
        self.assertTrue(rows[0]["rightsDRMrequired"])
        self.assertIsNone(rows[1]["rightsDRMrequired"])
        self.assertIsNone(rows[2]["rightsDRMrequired"])

    def test_podcast_parent_sku_allows_child_episode_matching(self) -> None:
        fields = _fields(
            [
                "assetNameSDVI",
                "contentType",
                "titleVod",
                "titleSeries",
                "idSku",
                "vodSeriesId (SKU)",
                "seasonNumber",
                "episodeAirOrder",
                "descriptionShort",
                "actorName1",
                "actorOrder1",
            ]
        )
        rows = [
            {
                "contentType": "series",
                "titleVod": "Output Parent Title",
                "titleSeries": "Output Parent Title",
                "idSku": "1111111111111",
            },
            {
                "contentType": "episode",
                "titleVod": "Episode 5",
                "titleSeries": "Different Output Title",
                "vodSeriesId (SKU)": "1111111111111",
                "seasonNumber": 2,
                "episodeAirOrder": 5,
            },
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            smart_sheet = Path(temp_dir) / "metadata.csv"
            smart_sheet.write_text(
                "Type,Title,Series,Season,Episode,New SKU,Short Description [110 Characters],Actors\n"
                "PODCAST,Podcast Parent,Podcast Parent,,,1111111111111,Podcast short,\n"
                "EPISODE,Podcast Episode 5,Podcast Parent,2,5,,Episode short,Podcast Actor\n",
                encoding="utf-8",
            )

            matches = apply_metadata_smart_sheet(rows, fields, load_metadata_smart_sheet_store([smart_sheet]))

        self.assertEqual(
            [match.matched_on for match in matches],
            ["New SKU -> idSku", "Matched parent series + Season/Episode"],
        )
        self.assertEqual(rows[0]["descriptionShort"], "Podcast short")
        self.assertEqual(rows[1]["descriptionShort"], "Episode short")
        self.assertEqual(rows[1]["actorName1"], "Podcast Actor")
        self.assertEqual(rows[1]["actorOrder1"], 1)


def _fields(headers: list[str]) -> list[TargetField]:
    return [TargetField(header, header, index) for index, header in enumerate(headers, start=1)]
