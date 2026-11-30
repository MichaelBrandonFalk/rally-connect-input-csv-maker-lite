from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from .mapper import MappingWarning, TargetField
from .readers import read_source
from .sku_rules import format_sku_value, is_sku_header

START_DATE_ALIASES = [
    "assetVodStartDate",
    "VOD Start Date",
    "TVOD Start Date",
    "Avail Start",
    "Avail Start Date",
    "Start",
    "Start Date",
    "Window Start",
    "Rights Start",
    "License Start",
]

END_DATE_ALIASES = [
    "assetVodEndDate",
    "VOD End Date",
    "TVOD End Date",
    "Avail End",
    "Avail End Date",
    "End",
    "End Date",
    "FixedEndDate",
    "Fixed End Date",
    "Window End",
    "Rights End",
    "License End",
]

AVAILS_RECORD_MATCH_ALIASES = [
    "ExternalReference",
    "External Reference",
    "External Ref",
    "assetNameSDVI",
    "Asset Name SDVI",
    "TitleInternalAlias",
    "Title Internal Alias",
    "Episode Title Internal Alias",
    "Series Title Internal Alias",
    "TitleDisplayUnlimited",
    "Title Display Unlimited",
    "Episode Title Display Unlimited",
    "Series Title Display Unlimited",
    "Title",
    "Program Title",
    "NewSku",
    "New SKU",
    "SKU",
    "Sku",
    "ContentID",
    "EpisodeContentID",
    "Episode ContentID",
    "SeriesContentID",
    "Series ContentID",
    "SeasonContentID",
    "Season ContentID",
    "CVP_SKU",
    "CVP SKU",
    "RetailerID1",
    "RetailerEpisodeID1",
    "RetailerSeriesID",
    "Guid",
    "GUID",
    "GracenoteID",
    "TMS ID",
    "MediaID",
    "ProgramID",
    "CVPmediaId",
    "CVPProgramID",
    "CVPProgamrID",
]

AVAILS_ALID_MATCH_ALIASES = [
    "ALID",
    "ALID1",
    "ALID 1",
    "Avail ALID",
]

ROW_MATCH_HEADERS = [
    "assetNameSDVI",
    "idSku",
    "idSku_CVP",
    "IdGUID",
    "idTMS",
    "idMedia (MediaGenix)",
    "idProduct (MediaGenix)",
    "titleVod",
    "titleEpisode",
    "titleSeries",
]

EPISODE_UNSAFE_ROW_MATCH_HEADERS = {
    "titleVod",
    "titleEpisode",
    "titleSeries",
}

AVAILS_FIELD_ALIASES = {
    "idSku": ["NewSku", "New SKU"],
    "idSku_CVP": ["ContentID", "EpisodeContentID", "Episode ContentID", "CVP_SKU", "CVP SKU"],
    "vodSeriesId (SKU)": [
        "Series NewSku",
        "Series New SKU",
        "ParentSeriesMediaID",
        "SeriesAltID",
        "Series Alt ID",
    ],
    "vodSeriesId (SKU)_CVP": [
        "vodSeriesId (SKU)_CVP",
        "Series ContentID",
        "Series CVP_SKU",
        "Series CVP SKU",
        "CVP Series ID",
        "SeriesAltID",
        "Series Alt ID",
    ],
    "vodSeasonId (SKU)": ["Season NewSku", "Season New SKU", "SeasonAltID", "Season Alt ID"],
    "vodSeasonId (SKU)_CVP": [
        "vodSeasonId (SKU)_CVP",
        "Season ContentID",
        "Season CVP_SKU",
        "Season CVP SKU",
        "CVP Season ID",
        "SeasonAltID",
        "Season Alt ID",
    ],
}

AVAILS_HEADER_HINTS = {
    "assetNameSDVI",
    "ExternalReference",
    "TitleInternalAlias",
    "TitleDisplayUnlimited",
    "EpisodeTitleInternalAlias",
    "EpisodeTitleDisplayUnlimited",
    "SeriesTitleInternalAlias",
    "SeriesTitleDisplayUnlimited",
    "WorkType",
    "ContentID",
    "SeriesContentID",
    "SeasonContentID",
    "EpisodeContentID",
    "SeriesAltID",
    "SeasonAltID",
    "ALID",
    "NewSku",
    "RetailerID1",
    "RetailerEpisodeID1",
    "RetailerSeriesID",
    "Start",
    "End",
    "FixedEndDate",
}

AVAILS_TOP_LEVEL_HEADERS = {
    "avail",
    "availtrans",
    "availasset",
    "availmetadata",
    "disposition",
    "cablelabsmetadata",
}

MOVIE_RETAILER_ID_ALIASES = ["RetailerID1", "Retailer ID1", "Retailer ID 1", "RetailerID", "Retailer ID"]
EPISODE_RETAILER_ID_ALIASES = [
    "RetailerEpisodeID1",
    "Retailer Episode ID1",
    "Retailer Episode ID 1",
    "RetailerEpisodeID",
]
SERIES_RETAILER_ID_ALIASES = ["RetailerSeriesID", "Retailer Series ID", "RetailerSeriesID1"]

PARENT_SKU_HEADERS = {
    "vodSeasonId (SKU)_CVP",
    "vodSeasonId (SKU)",
    "vodSeriesId (SKU)_CVP",
    "vodSeriesId (SKU)",
}
AVAILS_PARENT_SKU_CONFLICT_KEY = "_avails_parent_sku_conflicts"
AVAILS_PARENT_SKU_CONFLICT_MESSAGE = "Parent Skus from WhatsON and Avails do not match"


@dataclass(frozen=True)
class AvailsDateEntry:
    start_date: Any
    end_date: Any
    field_values: dict[str, Any]
    retailer_ids: dict[str, Any]
    source_file: str
    source_row: str


@dataclass(frozen=True)
class AvailsDateMatch:
    row_number: int
    matched_on: str
    matched_value: str
    applied_fields: list[str]


class AvailsDateStore:
    def __init__(
        self,
        entries_by_key: dict[str, AvailsDateEntry | None],
        entries_by_alid_key: dict[str, AvailsDateEntry | None],
    ) -> None:
        self.entries_by_key = entries_by_key
        self.entries_by_alid_key = entries_by_alid_key

    @classmethod
    def from_paths(cls, paths: list[Path]) -> AvailsDateStore:
        entries_by_key: dict[str, AvailsDateEntry | None] = {}
        entries_by_alid_key: dict[str, AvailsDateEntry | None] = {}
        for path in paths:
            for record in _read_avails_records(path):
                entry = _entry_from_record(record)
                if entry is None:
                    continue
                for key, _, _ in _candidate_keys_from_record(record):
                    _add_index_entry(entries_by_key, key, entry)
                for key, _, _ in _candidate_alid_keys_from_record(record):
                    _add_index_entry(entries_by_alid_key, key, entry)
        return cls(entries_by_key, entries_by_alid_key)

    def find(
        self,
        row: dict[str, Any],
        field_by_header: dict[str, TargetField],
    ) -> tuple[AvailsDateEntry, str, str] | None:
        for key, label, value in _candidate_keys_from_row(row, field_by_header):
            entry = self.entries_by_key.get(key)
            if entry is not None:
                return entry, label, value
        for key, label, value in _candidate_alid_keys_from_row(row):
            entry = self.entries_by_alid_key.get(key)
            if entry is not None:
                return entry, label, value
        return None


def _add_index_entry(
    entries_by_key: dict[str, AvailsDateEntry | None],
    key: str,
    entry: AvailsDateEntry,
) -> None:
    existing = entries_by_key.get(key)
    if existing is None and key in entries_by_key:
        return
    if existing is not None and not _same_dates(existing, entry):
        entries_by_key[key] = None
    else:
        entries_by_key[key] = entry


def apply_avails_dates(
    rows: list[dict[str, Any]],
    fields: list[TargetField],
    avails_paths: list[Path] | None,
) -> list[AvailsDateMatch]:
    if not avails_paths:
        return []

    store = AvailsDateStore.from_paths(avails_paths)
    field_by_header = {field.header: field for field in fields if field.occurrence == 1}
    start_field = field_by_header.get("assetVodStartDate")
    end_field = field_by_header.get("assetVodEndDate")
    id_tms_field = field_by_header.get("idTMS")
    id_tms_series_field = field_by_header.get("idTMS_series")

    matches: list[AvailsDateMatch] = []
    for row_number, row in enumerate(rows, start=1):
        match = store.find(row, field_by_header)
        if not match:
            continue
        entry, matched_on, matched_value = match
        applied: list[str] = []
        retailer_series_id = entry.retailer_ids.get("series")
        if not _is_blank(retailer_series_id):
            row["_avails_retailer_series_id"] = _format_avails_value(retailer_series_id)
        retailer_episode_id = entry.retailer_ids.get("episode")
        if not _is_blank(retailer_episode_id):
            row["_avails_retailer_episode_id"] = _format_avails_value(retailer_episode_id)
        if id_tms_field:
            id_tms_value = _retailer_id_for_row(row, field_by_header, entry)
            if not _is_blank(id_tms_value):
                row[id_tms_field.key] = _format_avails_value(id_tms_value)
                applied.append(id_tms_field.header)
        if id_tms_series_field:
            id_tms_series_value = _series_retailer_id_for_row(row, field_by_header, entry)
            if not _is_blank(id_tms_series_value):
                row[id_tms_series_field.key] = _format_avails_value(id_tms_series_value)
                applied.append(id_tms_series_field.header)
        for header, value in entry.field_values.items():
            field = field_by_header.get(header)
            if not field or _is_blank(value):
                continue
            formatted_value = _format_avails_value(value)
            current_value = row.get(field.key)
            if _is_blank(current_value):
                row[field.key] = formatted_value
                applied.append(field.header)
            elif header in PARENT_SKU_HEADERS and not _values_match(current_value, formatted_value):
                _add_parent_sku_conflict(row, header)
        if start_field and not _is_blank(entry.start_date):
            row[start_field.key] = _format_date_value(entry.start_date)
            applied.append(start_field.header)
        if end_field and not _is_blank(entry.end_date):
            row[end_field.key] = _format_date_value(entry.end_date)
            applied.append(end_field.header)
        if applied:
            row["_avails_match"] = matched_value
            row["_avails_match_type"] = matched_on
            matches.append(
                AvailsDateMatch(
                    row_number=row_number,
                    matched_on=matched_on,
                    matched_value=matched_value,
                    applied_fields=applied,
                )
            )
    matches.extend(_apply_parent_episode_rollups(rows, field_by_header, start_field, end_field))
    return matches


def validate_avails_parent_sku_conflicts(
    rows: list[dict[str, Any]],
) -> list[MappingWarning]:
    warnings: list[MappingWarning] = []
    for output_row_number, row in enumerate(rows, start=1):
        conflicts = sorted(str(value) for value in row.get(AVAILS_PARENT_SKU_CONFLICT_KEY, []) if value)
        if not conflicts:
            continue
        warnings.append(
            MappingWarning(
                row_number=output_row_number,
                source_file=str(row.get("_source_file", "")),
                source_row=str(row.get("_source_row", "")),
                field=", ".join(conflicts),
                message=AVAILS_PARENT_SKU_CONFLICT_MESSAGE,
            )
        )
    return warnings


def clear_avails_dates(rows: list[dict[str, Any]], fields: list[TargetField]) -> None:
    for field in fields:
        if field.header not in {"assetVodStartDate", "assetVodEndDate"}:
            continue
        for row in rows:
            if field.key in row:
                row[field.key] = None


def _apply_parent_episode_rollups(
    rows: list[dict[str, Any]],
    field_by_header: dict[str, TargetField],
    start_field: TargetField | None,
    end_field: TargetField | None,
) -> list[AvailsDateMatch]:
    if not start_field and not end_field and not field_by_header.get("idTMS"):
        return []

    episodes_by_series: dict[str, list[dict[str, Any]]] = {}
    episodes_by_season: dict[tuple[str, str], list[dict[str, Any]]] = {}

    for row in rows:
        if _content_type(row, field_by_header) != "episode" or _is_blank(row.get("_avails_match")):
            continue
        series_key = _series_key(row, field_by_header)
        season_key = _season_key(_row_value(row, field_by_header, "seasonNumber"))
        if not series_key:
            continue
        episodes_by_series.setdefault(series_key, []).append(row)
        if season_key:
            episodes_by_season.setdefault((series_key, season_key), []).append(row)

    matches: list[AvailsDateMatch] = []
    for row_number, row in enumerate(rows, start=1):
        content_type = _content_type(row, field_by_header)
        series_key = _series_key(row, field_by_header)
        if not series_key:
            continue

        if content_type == "series":
            episodes = episodes_by_series.get(series_key, [])
            matched_on = "seriesEpisodeAvailsRollup"
            matched_value = str(_row_value(row, field_by_header, "titleSeries") or _row_value(row, field_by_header, "titleVod") or "")
        elif content_type == "season":
            season_key = _season_key(_row_value(row, field_by_header, "seasonNumber"))
            if not season_key:
                continue
            episodes = episodes_by_season.get((series_key, season_key), [])
            matched_on = "seasonEpisodeAvailsRollup"
            matched_value = f"{_row_value(row, field_by_header, 'titleSeries') or _row_value(row, field_by_header, 'titleVod') or ''} season {season_key}"
        else:
            continue

        applied = _set_parent_dates_from_episodes(row, episodes, start_field, end_field)
        if content_type == "series":
            applied.extend(_set_parent_id_tms_from_episodes(row, episodes, field_by_header))
            applied.extend(_set_parent_id_tms_series_from_episodes(row, episodes, field_by_header))
        if not applied:
            continue
        row["_avails_match"] = matched_value
        row["_avails_match_type"] = matched_on
        matches.append(
            AvailsDateMatch(
                row_number=row_number,
                matched_on=matched_on,
                matched_value=matched_value,
                applied_fields=applied,
            )
        )
    return matches


def _set_parent_dates_from_episodes(
    row: dict[str, Any],
    episodes: list[dict[str, Any]],
    start_field: TargetField | None,
    end_field: TargetField | None,
) -> list[str]:
    if not episodes:
        return []

    applied: list[str] = []
    if start_field:
        start_date = _earliest_episode_date(episodes, start_field)
        if start_date is not None:
            row[start_field.key] = start_date
            applied.append(start_field.header)
    if end_field:
        end_date = _earliest_episode_date(episodes, end_field)
        if end_date is not None:
            row[end_field.key] = end_date
            applied.append(end_field.header)
    return applied


def _earliest_episode_date(episodes: list[dict[str, Any]], field: TargetField) -> Any:
    dated_values = []
    for episode in episodes:
        value = episode.get(field.key)
        comparable = _date_sort_value(value)
        if comparable is not None:
            dated_values.append((comparable, value))
    if not dated_values:
        return None
    return min(dated_values, key=lambda item: item[0])[1]


def _entry_from_record(record: dict[str, Any]) -> AvailsDateEntry | None:
    start_date = _first_record_value(record, START_DATE_ALIASES)
    end_date = _first_record_value(record, END_DATE_ALIASES)
    field_values = _field_values_from_record(record)
    retailer_ids = _retailer_ids_from_record(record)
    if _is_blank(start_date) and _is_blank(end_date) and not field_values and not retailer_ids:
        return None
    return AvailsDateEntry(
        start_date=start_date,
        end_date=end_date,
        field_values=field_values,
        retailer_ids=retailer_ids,
        source_file=str(record.get("_source_file", "")),
        source_row=str(record.get("_source_row", "")),
    )


def _field_values_from_record(record: dict[str, Any]) -> dict[str, Any]:
    values: dict[str, Any] = {}
    for header, aliases in AVAILS_FIELD_ALIASES.items():
        value = _first_record_value(record, aliases)
        if _is_blank(value):
            continue
        if is_sku_header(header):
            value = format_sku_value(header, value)
        if not _is_blank(value):
            values[header] = value
    return values


def _retailer_ids_from_record(record: dict[str, Any]) -> dict[str, Any]:
    sheet_type = _avails_record_type(record)
    values: dict[str, Any] = {}
    if sheet_type == "movie":
        movie_id = _first_record_value(record, MOVIE_RETAILER_ID_ALIASES)
        if not _is_blank(movie_id):
            values["movie"] = movie_id
    elif sheet_type == "tv":
        episode_id = _first_record_value(record, EPISODE_RETAILER_ID_ALIASES)
        series_id = _first_record_value(record, SERIES_RETAILER_ID_ALIASES)
        if not _is_blank(episode_id):
            values["episode"] = episode_id
        if not _is_blank(series_id):
            values["series"] = series_id
    return values


def _retailer_id_for_row(
    row: dict[str, Any],
    field_by_header: dict[str, TargetField],
    entry: AvailsDateEntry,
) -> Any:
    content_type = _content_type(row, field_by_header)
    if content_type == "movie":
        return entry.retailer_ids.get("movie")
    if content_type == "episode":
        return entry.retailer_ids.get("episode")
    if content_type == "series":
        return entry.retailer_ids.get("series")
    return None


def _series_retailer_id_for_row(
    row: dict[str, Any],
    field_by_header: dict[str, TargetField],
    entry: AvailsDateEntry,
) -> Any:
    content_type = _content_type(row, field_by_header)
    if content_type in {"episode", "series", "show"}:
        return entry.retailer_ids.get("series")
    return None


def _set_parent_id_tms_from_episodes(
    row: dict[str, Any],
    episodes: list[dict[str, Any]],
    field_by_header: dict[str, TargetField],
) -> list[str]:
    id_tms_field = field_by_header.get("idTMS")
    if not id_tms_field:
        return []
    for episode in episodes:
        value = episode.get("_avails_retailer_series_id")
        if not _is_blank(value):
            row[id_tms_field.key] = _format_avails_value(value)
            return [id_tms_field.header]
    return []


def _set_parent_id_tms_series_from_episodes(
    row: dict[str, Any],
    episodes: list[dict[str, Any]],
    field_by_header: dict[str, TargetField],
) -> list[str]:
    id_tms_series_field = field_by_header.get("idTMS_series")
    if not id_tms_series_field:
        return []
    for episode in episodes:
        value = episode.get("_avails_retailer_series_id")
        if not _is_blank(value):
            row[id_tms_series_field.key] = _format_avails_value(value)
            return [id_tms_series_field.header]
    return []


def _candidate_keys_from_record(record: dict[str, Any]) -> list[tuple[str, str, str]]:
    candidates: list[tuple[str, str, str]] = []
    for alias in AVAILS_RECORD_MATCH_ALIASES:
        value = _record_value(record, alias)
        if not _is_blank(value):
            candidates.append((_match_key(value), alias, str(value)))
    return _unique_candidates(candidates)


def _candidate_alid_keys_from_record(record: dict[str, Any]) -> list[tuple[str, str, str]]:
    candidates: list[tuple[str, str, str]] = []
    for alias in AVAILS_ALID_MATCH_ALIASES:
        value = _record_value(record, alias)
        if not _is_blank(value):
            candidates.append((_match_key(value), alias, str(value)))
    return _unique_candidates(candidates)


def _candidate_keys_from_row(
    row: dict[str, Any],
    field_by_header: dict[str, TargetField],
) -> list[tuple[str, str, str]]:
    candidates: list[tuple[str, str, str]] = []
    content_type = _content_type(row, field_by_header)

    series = _row_value(row, field_by_header, "titleSeries")
    episode = _row_value(row, field_by_header, "titleEpisode")
    if content_type != "episode" and not _is_blank(series) and not _is_blank(episode):
        value = f"{series} | {episode}"
        candidates.append((_match_key(value), "titleSeries+titleEpisode", value))

    for header in ROW_MATCH_HEADERS:
        if content_type == "episode" and header in EPISODE_UNSAFE_ROW_MATCH_HEADERS:
            continue
        value = _row_value(row, field_by_header, header)
        if not _is_blank(value):
            candidates.append((_match_key(value), header, str(value)))
    return _unique_candidates(candidates)


def _candidate_alid_keys_from_row(row: dict[str, Any]) -> list[tuple[str, str, str]]:
    candidates: list[tuple[str, str, str]] = []
    for row_key, label in [
        ("_whatson_vod_id_sku", "WhatsOn VOD ID SKU -> ALID"),
        ("_whatson_vod_id_sku_cvp", "WhatsOn VOD ID SKU CVP -> ALID"),
    ]:
        value = row.get(row_key)
        if not _is_blank(value):
            candidates.append((_match_key(value), label, str(value)))
    return _unique_candidates(candidates)


def _unique_candidates(candidates: list[tuple[str, str, str]]) -> list[tuple[str, str, str]]:
    seen: set[str] = set()
    unique: list[tuple[str, str, str]] = []
    for key, label, value in candidates:
        if key and key not in seen:
            seen.add(key)
            unique.append((key, label, value))
    return unique


def _first_record_value(record: dict[str, Any], aliases: list[str]) -> Any:
    for alias in aliases:
        value = _record_value(record, alias)
        if not _is_blank(value):
            return value
    return None


def _record_value(record: dict[str, Any], alias: str) -> Any:
    if alias in record:
        return record[alias]
    normalized_alias = _match_key(alias)
    for key, value in record.items():
        normalized_key = _match_key(key)
        if normalized_key == normalized_alias:
            return value
        suffix = normalized_key.removeprefix(normalized_alias)
        if suffix.isdigit():
            return value
    return None


def _read_avails_records(path: Path) -> list[dict[str, Any]]:
    path = path.expanduser().resolve()
    if path.suffix.lower() not in {".xlsx", ".xlsm"}:
        records = read_source(path)
        for record in records:
            record["_avails_sheet_type"] = _avails_record_type(record)
        return records

    workbook = load_workbook(path, data_only=True, read_only=True)
    typed_sheet_names = [
        name for name in workbook.sheetnames if _sheet_type_from_name(name) and not _is_non_data_sheet(name)
    ]
    sheet_names = typed_sheet_names or [
        name for name in workbook.sheetnames if not _is_non_data_sheet(name)
    ]

    records: list[dict[str, Any]] = []
    for name in sheet_names:
        worksheet = workbook[name]
        rows = list(worksheet.iter_rows(values_only=True))
        if not rows:
            continue
        header_index = _detect_avails_header_row(rows)
        if header_index is None:
            continue
        headers = _dedupe_headers(rows[header_index])
        for offset, raw_row in enumerate(rows[header_index + 1 :], start=header_index + 2):
            if not _has_values(raw_row):
                continue
            record = {
                header: value
                for header, value in zip(headers, raw_row)
                if header and value not in (None, "")
            }
            if not record or _is_requirement_row(record):
                continue
            record["_source_file"] = str(path)
            record["_source_sheet"] = name
            record["_source_row"] = offset
            record["_avails_sheet_type"] = _sheet_type_from_name(name) or _avails_record_type(record)
            records.append(record)
    workbook.close()
    return records


def _detect_avails_header_row(rows: list[tuple[Any, ...]]) -> int | None:
    best_index: int | None = None
    best_score = 0.0
    hint_keys = {_match_key(value) for value in AVAILS_HEADER_HINTS}
    for index, row in enumerate(rows[:25]):
        labels = [str(value).strip() for value in row if value not in (None, "")]
        if len(labels) < 2:
            continue
        normalized_labels = [_match_key(label) for label in labels]
        hint_count = sum(1 for label in normalized_labels if label in hint_keys)
        top_level_count = sum(1 for label in normalized_labels if label in AVAILS_TOP_LEVEL_HEADERS)
        score = (hint_count * 10) + len(set(normalized_labels)) - (top_level_count * 5)
        if score > best_score:
            best_score = score
            best_index = index
    return best_index


def _dedupe_headers(row: tuple[Any, ...]) -> list[str]:
    counts: dict[str, int] = {}
    headers: list[str] = []
    for index, value in enumerate(row, start=1):
        label = str(value).strip() if value not in (None, "") else f"column_{index}"
        counts[label] = counts.get(label, 0) + 1
        headers.append(label if counts[label] == 1 else f"{label}__{counts[label]}")
    return headers


def _has_values(values: Any) -> bool:
    return any(value not in (None, "") for value in values)


def _is_requirement_row(record: dict[str, Any]) -> bool:
    values = [str(value).strip().lower() for value in record.values() if value not in (None, "")]
    return bool(values) and sum(1 for value in values if value.startswith("//") or value.startswith("/req")) >= max(2, len(values) // 2)


def _sheet_type_from_name(sheet_name: Any) -> str:
    key = _match_key(sheet_name)
    if key in {"movie", "movies"} or "movie" in key:
        return "movie"
    if key in {"tv", "television", "episode", "episodes"}:
        return "tv"
    return ""


def _is_non_data_sheet(sheet_name: Any) -> bool:
    key = _match_key(sheet_name)
    return "dictionary" in key or "instruction" in key or "faq" in key


def _avails_record_type(record: dict[str, Any]) -> str:
    sheet_type = str(record.get("_avails_sheet_type") or "").strip().lower()
    if sheet_type in {"movie", "tv"}:
        return sheet_type
    work_type = str(_first_record_value(record, ["WorkType", "Work Type", "contentType"]) or "").strip().lower()
    if work_type == "movie":
        return "movie"
    if work_type in {"episode", "season", "series", "tv"}:
        return "tv"
    return ""


def _row_value(row: dict[str, Any], field_by_header: dict[str, TargetField], header: str) -> Any:
    field = field_by_header.get(header)
    if not field:
        return None
    return row.get(field.key)


def _content_type(row: dict[str, Any], field_by_header: dict[str, TargetField]) -> str:
    return str(_row_value(row, field_by_header, "contentType") or "").strip().lower()


def _series_key(row: dict[str, Any], field_by_header: dict[str, TargetField]) -> str:
    value = _row_value(row, field_by_header, "titleSeries") or _row_value(row, field_by_header, "titleVod")
    text = str(value or "")
    text = re.sub(r"\s+\((series|season\s+\d+)\s+placeholder\)\s*$", "", text, flags=re.IGNORECASE)
    return _match_key(text)


def _season_key(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    text = str(value).strip()
    if re.fullmatch(r"\d+(\.0+)?", text):
        return str(int(float(text)))
    return text


def _same_dates(first: AvailsDateEntry, second: AvailsDateEntry) -> bool:
    return _format_date_value(first.start_date) == _format_date_value(second.start_date) and _format_date_value(
        first.end_date
    ) == _format_date_value(second.end_date)


def _format_date_value(value: Any) -> Any:
    if _is_blank(value):
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if not isinstance(value, str):
        return value
    stripped = value.strip()
    for pattern in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%Y/%m/%d"):
        try:
            return datetime.strptime(stripped, pattern).date().isoformat()
        except ValueError:
            continue
    return stripped


def _format_avails_value(value: Any) -> Any:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return value


def _add_parent_sku_conflict(row: dict[str, Any], header: str) -> None:
    conflicts = row.setdefault(AVAILS_PARENT_SKU_CONFLICT_KEY, set())
    if isinstance(conflicts, set):
        conflicts.add(header)
    elif isinstance(conflicts, list):
        conflicts.append(header)
    else:
        row[AVAILS_PARENT_SKU_CONFLICT_KEY] = {header}


def _values_match(first: Any, second: Any) -> bool:
    return _compare_value(first) == _compare_value(second)


def _compare_value(value: Any) -> str:
    formatted = _format_avails_value(value)
    return str(formatted).strip().lower()


def _date_sort_value(value: Any) -> date | None:
    formatted = _format_date_value(value)
    if isinstance(formatted, datetime):
        return formatted.date()
    if isinstance(formatted, date):
        return formatted
    if not isinstance(formatted, str):
        return None
    try:
        return datetime.strptime(formatted, "%Y-%m-%d").date()
    except ValueError:
        return None


def _match_key(value: Any) -> str:
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return re.sub(r"[^a-z0-9]+", "", str(value).lower())


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and not value.strip():
        return True
    return False
