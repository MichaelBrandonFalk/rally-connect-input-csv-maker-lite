from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .countries import normalize_country_origin
from .mapper import TargetField, normalize_premiere_date, normalize_rating_value, normalize_title_keywords
from .readers import read_sources
from .sku_rules import format_sku_value

SMART_SHEET_TARGET_DETAILS = {
    "actorName1": "Narrator, Actors",
    "actorOrder1": "Narrator, Actors",
    "actorName2": "Actors",
    "actorOrder2": "Actors",
    "actorName3": "Actors",
    "actorOrder3": "Actors",
    "actorName4": "Actors",
    "actorOrder4": "Actors",
    "countryOrigin": "Country of Origin",
    "director1": "Directors",
    "director2": "Directors",
    "genreMain": "Genre",
    "genreSub1": "Genre",
    "genreSub2": "Genre",
    "premiereDate": "Global Premiere Date",
    "premiereYear": "Global Premiere Date year",
    "productionYear": "Global Premiere Date year",
    "titleKeywords": "Key Words",
    "idSku": "New SKU",
    "producer1": "Producer, Producers",
    "producer2": "Producer, Producers",
    "studio": "Provider",
    "productionCompany": "Provider",
    "ratingTV": "Rating",
    "rightsDRMrequired": "DRM Protected",
    "descriptionLong": "Short Description [110 Characters]",
    "descriptionMedium": "Short Description [110 Characters]",
    "descriptionShort": "Short Description [110 Characters]",
    "descriptionSeason": "Matched parent season Short Description [110 Characters]",
    "descriptionSeries": "Matched parent series Short Description [110 Characters]",
    "writer1": "Writers",
    "writer2": "Writers",
}

_AMBIGUOUS = object()


@dataclass(frozen=True)
class MetadataSmartSheetRecord:
    data: dict[str, Any]
    source_file: str
    source_row: str
    external_id: str | None
    new_sku: str | None
    content_type: str
    title_key: str | None
    series_key: str | None
    season_key: str | None
    episode_key: str | None


@dataclass(frozen=True)
class MetadataSmartSheetMatch:
    row_number: int
    matched_on: str
    matched_value: str
    source_file: str
    source_row: str
    applied_fields: list[str]


class MetadataSmartSheetStore:
    def __init__(self, records: list[dict[str, Any]]) -> None:
        self.records = [_record_from_source(record) for record in records if _record_has_smart_sheet_data(record)]
        self.by_external_id = _unique_index(self.records, lambda record: record.external_id)
        self.by_new_sku = _unique_index(self.records, lambda record: record.new_sku)
        self.by_series = _unique_index(
            [record for record in self.records if _is_series_record(record)],
            lambda record: record.series_key or record.title_key,
        )
        self.by_season = _unique_index(
            [record for record in self.records if _is_season_record(record)],
            lambda record: _series_season_key(record.series_key, record.season_key),
        )
        self.by_episode = _unique_index(
            [record for record in self.records if _is_episode_record(record)],
            lambda record: _series_episode_key(record.series_key, record.season_key, record.episode_key),
        )


def load_metadata_smart_sheet_store(paths: list[Path] | None) -> MetadataSmartSheetStore:
    return MetadataSmartSheetStore(read_sources(paths or []))


def apply_metadata_smart_sheet(
    rows: list[dict[str, Any]],
    fields: list[TargetField],
    store: MetadataSmartSheetStore,
) -> list[MetadataSmartSheetMatch]:
    if not store.records:
        return []

    field_by_header = {field.header: field for field in fields if field.occurrence == 1}
    series_context: dict[str, str] = {}
    direct_matches: dict[int, MetadataSmartSheetRecord] = {}
    matches: list[MetadataSmartSheetMatch] = []

    for row_number, row in enumerate(rows, start=1):
        record, matched_on, matched_value = _direct_match(row, field_by_header, store)
        if not record:
            continue
        direct_matches[id(row)] = record
        applied = _apply_record_values(row, field_by_header, record)
        applied.extend(_apply_parent_description_values(row, field_by_header, record, store))
        _remember_series_context(row, field_by_header, record, series_context)
        matches.append(_match(row_number, row, record, matched_on, matched_value, applied))

    for row_number, row in enumerate(rows, start=1):
        if id(row) in direct_matches:
            continue
        record, matched_on, matched_value = _child_match(row, field_by_header, store, series_context)
        if not record:
            continue
        applied = _apply_record_values(row, field_by_header, record)
        applied.extend(_apply_parent_description_values(row, field_by_header, record, store))
        matches.append(_match(row_number, row, record, matched_on, matched_value, applied))

    return matches


def _direct_match(
    row: dict[str, Any],
    field_by_header: dict[str, TargetField],
    store: MetadataSmartSheetStore,
) -> tuple[MetadataSmartSheetRecord | None, str, str]:
    external_id = _row_value(row, field_by_header, "assetNameSDVI")
    external_key = _exact_key(external_id)
    if external_key:
        record = store.by_external_id.get(external_key)
        if record:
            return record, "External ID -> assetNameSDVI", external_key

    id_sku = format_sku_value("idSku", _row_value(row, field_by_header, "idSku"))
    if id_sku:
        record = store.by_new_sku.get(id_sku)
        if record:
            return record, "New SKU -> idSku", id_sku

    return None, "", ""


def _child_match(
    row: dict[str, Any],
    field_by_header: dict[str, TargetField],
    store: MetadataSmartSheetStore,
    series_context: dict[str, str],
) -> tuple[MetadataSmartSheetRecord | None, str, str]:
    smart_series_key = None
    matched_context_key = None
    for context_key in _child_series_context_keys(row, field_by_header):
        smart_series_key = series_context.get(context_key)
        if smart_series_key:
            matched_context_key = context_key
            break
    if not smart_series_key:
        return None, "", ""

    season_key = _number_key(_row_value(row, field_by_header, "seasonNumber"))
    if not season_key:
        return None, "", ""

    content_type = _content_type(row, field_by_header)
    if content_type == "episode":
        episode_key = _number_key(_row_value(row, field_by_header, "episodeAirOrder"))
        lookup_key = _series_episode_key(smart_series_key, season_key, episode_key)
        if lookup_key and (record := store.by_episode.get(lookup_key)):
            return record, "Matched parent series + Season/Episode", matched_context_key or lookup_key
    elif content_type == "season":
        lookup_key = _series_season_key(smart_series_key, season_key)
        if lookup_key and (record := store.by_season.get(lookup_key)):
            return record, "Matched parent series + Season", matched_context_key or lookup_key

    return None, "", ""


def _apply_record_values(
    row: dict[str, Any],
    field_by_header: dict[str, TargetField],
    record: MetadataSmartSheetRecord,
) -> list[str]:
    applied: list[str] = []

    applied.extend(_apply_people(row, field_by_header, "Narrator", ["actorName1"], ["actorOrder1"], record, 1))
    applied.extend(_apply_people(row, field_by_header, "Actors", [f"actorName{index}" for index in range(1, 5)], [f"actorOrder{index}" for index in range(1, 5)], record, 4))
    applied.extend(_apply_people(row, field_by_header, "Directors", ["director1", "director2"], [], record, 2))
    applied.extend(_apply_people(row, field_by_header, "Producer", ["producer1", "producer2"], [], record, 2))
    applied.extend(_apply_people(row, field_by_header, "Producers", ["producer1", "producer2"], [], record, 2))
    applied.extend(_apply_people(row, field_by_header, "Writers", ["writer1", "writer2"], [], record, 2))

    country = _record_value(record.data, ["Country of Origin", "Country Origin", "countryOrigin"])
    if not _is_blank(country):
        applied.extend(_set_value(row, field_by_header, "countryOrigin", normalize_country_origin(country)))

    provider = _record_value(record.data, ["Provider"])
    if not _is_blank(provider):
        applied.extend(_set_value(row, field_by_header, "studio", provider))
        applied.extend(_set_value(row, field_by_header, "productionCompany", provider))

    genre = _record_value(record.data, ["Genre"])
    if not _is_blank(genre):
        applied.extend(_apply_split_values(row, field_by_header, ["genreMain", "genreSub1", "genreSub2"], genre, 3))

    premiere_date = normalize_premiere_date(_record_value(record.data, ["Global Premiere Date"]))
    if not _is_blank(premiere_date):
        applied.extend(_set_value(row, field_by_header, "premiereDate", premiere_date))
        year = _year_from_value(premiere_date)
        if year:
            applied.extend(_set_value(row, field_by_header, "premiereYear", year))
            applied.extend(_set_value(row, field_by_header, "productionYear", year))

    keywords = normalize_title_keywords(_record_value(record.data, ["Key Words", "Keywords"]))
    if not _is_blank(keywords):
        applied.extend(_set_value(row, field_by_header, "titleKeywords", keywords))

    new_sku = format_sku_value("idSku", _record_value(record.data, ["New SKU", "NewSku"]))
    if not _is_blank(new_sku):
        applied.extend(_set_value(row, field_by_header, "idSku", new_sku))

    rating = _normalize_rating(_record_value(record.data, ["Rating"]))
    if not _is_blank(rating):
        applied.extend(_set_value(row, field_by_header, "ratingTV", rating))

    if _record_has_any_header(record.data, ["DRM Protected"]):
        drm_required = _normalize_drm_protected(_record_raw_value(record.data, ["DRM Protected"]))
        applied.extend(_set_value(row, field_by_header, "rightsDRMrequired", drm_required))

    description = _record_value(record.data, ["Short Description [110 Characters]", "Short Description"])
    if not _is_blank(description):
        for header in ["descriptionLong", "descriptionMedium", "descriptionShort"]:
            applied.extend(_set_value(row, field_by_header, header, description))

    return _dedupe(applied)


def _apply_parent_description_values(
    row: dict[str, Any],
    field_by_header: dict[str, TargetField],
    record: MetadataSmartSheetRecord,
    store: MetadataSmartSheetStore,
) -> list[str]:
    if _content_type(row, field_by_header) not in {"season", "episode"}:
        return []

    applied: list[str] = []
    series_record = store.by_series.get(record.series_key or "")
    series_description = _short_description(series_record) if series_record else None
    if not _is_blank(series_description):
        applied.extend(_set_value(row, field_by_header, "descriptionSeries", series_description))

    if _content_type(row, field_by_header) == "episode":
        season_key = _series_season_key(record.series_key, record.season_key)
        season_record = store.by_season.get(season_key or "")
        season_description = _short_description(season_record) if season_record else None
        if not _is_blank(season_description):
            applied.extend(_set_value(row, field_by_header, "descriptionSeason", season_description))

    return _dedupe(applied)


def _remember_series_context(
    row: dict[str, Any],
    field_by_header: dict[str, TargetField],
    record: MetadataSmartSheetRecord,
    series_context: dict[str, str],
) -> None:
    if _content_type(row, field_by_header) != "series" or not _is_series_record(record):
        return
    smart_series_key = record.series_key or record.title_key
    if not smart_series_key:
        return
    for output_series_key in _parent_series_context_keys(row, field_by_header):
        series_context[output_series_key] = smart_series_key


def _apply_people(
    row: dict[str, Any],
    field_by_header: dict[str, TargetField],
    source_header: str,
    name_headers: list[str],
    order_headers: list[str],
    record: MetadataSmartSheetRecord,
    limit: int,
) -> list[str]:
    value = _record_value(record.data, [source_header])
    if _is_blank(value):
        return []

    names = _split_values(value)[:limit]
    if not names:
        return []

    applied: list[str] = []
    for header in [*name_headers, *order_headers]:
        applied.extend(_set_value(row, field_by_header, header, None, record_applied=False))

    for index, name in enumerate(names, start=1):
        applied.extend(_set_value(row, field_by_header, name_headers[index - 1], name))
        if index <= len(order_headers):
            applied.extend(_set_value(row, field_by_header, order_headers[index - 1], index))
    return _dedupe(applied)


def _apply_split_values(
    row: dict[str, Any],
    field_by_header: dict[str, TargetField],
    headers: list[str],
    value: Any,
    limit: int,
) -> list[str]:
    values = _split_values(value)[:limit]
    if not values:
        return []
    applied: list[str] = []
    for header in headers:
        applied.extend(_set_value(row, field_by_header, header, None, record_applied=False))
    for header, split_value in zip(headers, values, strict=False):
        applied.extend(_set_value(row, field_by_header, header, split_value))
    return _dedupe(applied)


def _set_value(
    row: dict[str, Any],
    field_by_header: dict[str, TargetField],
    header: str,
    value: Any,
    record_applied: bool = True,
) -> list[str]:
    field = field_by_header.get(header)
    if not field:
        return []
    row[field.key] = value
    return [header] if record_applied and not _is_blank(value) else []


def _record_from_source(record: dict[str, Any]) -> MetadataSmartSheetRecord:
    content_type = _normalize_content_type(_record_value(record, ["Type"]))
    title = _record_value(record, ["Title"])
    series = _record_value(record, ["Series"])
    if content_type == "series" and _is_blank(series):
        series = title
    external_id = _exact_key(_record_value(record, ["External ID", "External ID (Generated)", "External ID Generated"]))
    new_sku = format_sku_value("idSku", _record_value(record, ["New SKU", "NewSku"]))
    return MetadataSmartSheetRecord(
        data=record,
        source_file=str(record.get("_source_file", "")),
        source_row=str(record.get("_source_row", "")),
        external_id=external_id,
        new_sku=new_sku,
        content_type=content_type,
        title_key=_text_key(title),
        series_key=_text_key(series),
        season_key=_number_key(_record_value(record, ["Season", "Season Num", "seasonNumber"])),
        episode_key=_number_key(_record_value(record, ["Episode", "Episode Num", "episodeAirOrder"])),
    )


def _record_has_smart_sheet_data(record: dict[str, Any]) -> bool:
    return any(
        not _is_blank(_record_value(record, [header]))
        for header in [
            "External ID",
            "External ID (Generated)",
            "New SKU",
            "Narrator",
            "Actors",
            "Country of Origin",
            "Directors",
            "Genre",
            "Global Premiere Date",
            "Key Words",
            "Producer",
            "Producers",
            "Provider",
            "Rating",
            "DRM Protected",
            "Short Description [110 Characters]",
            "Writers",
            "Type",
            "Series",
            "Season",
            "Episode",
        ]
    )


def _match(
    row_number: int,
    row: dict[str, Any],
    record: MetadataSmartSheetRecord,
    matched_on: str,
    matched_value: str,
    applied: list[str],
) -> MetadataSmartSheetMatch:
    return MetadataSmartSheetMatch(
        row_number=row_number,
        matched_on=matched_on,
        matched_value=matched_value,
        source_file=record.source_file,
        source_row=record.source_row,
        applied_fields=_dedupe(applied),
    )


def _unique_index(
    records: list[MetadataSmartSheetRecord],
    key_func,
) -> dict[str, MetadataSmartSheetRecord]:
    index: dict[str, MetadataSmartSheetRecord | object] = {}
    for record in records:
        key = key_func(record)
        if not key:
            continue
        if key in index:
            index[key] = _AMBIGUOUS
        else:
            index[key] = record
    return {key: record for key, record in index.items() if record is not _AMBIGUOUS}


def _record_value(record: dict[str, Any], aliases: list[str]) -> Any:
    normalized = {_normalize_key(key): value for key, value in record.items()}
    for alias in aliases:
        value = normalized.get(_normalize_key(alias))
        if not _is_blank(value):
            return value
    return None


def _record_raw_value(record: dict[str, Any], aliases: list[str]) -> Any:
    normalized = {_normalize_key(key): value for key, value in record.items()}
    for alias in aliases:
        alias_key = _normalize_key(alias)
        if alias_key in normalized:
            return normalized[alias_key]
    return None


def _record_has_any_header(record: dict[str, Any], aliases: list[str]) -> bool:
    normalized_headers = {_normalize_key(key) for key in record}
    return any(_normalize_key(alias) in normalized_headers for alias in aliases)


def _row_value(row: dict[str, Any], field_by_header: dict[str, TargetField], header: str) -> Any:
    field = field_by_header.get(header)
    return row.get(field.key) if field else None


def _parent_series_context_keys(row: dict[str, Any], field_by_header: dict[str, TargetField]) -> list[str]:
    return _dedupe(
        [
            key
            for key in [
                _series_title_context_key(_row_value(row, field_by_header, "titleSeries")),
                _series_title_context_key(_row_value(row, field_by_header, "titleVod")),
                _series_sku_context_key(_row_value(row, field_by_header, "idSku")),
                _series_sku_context_key(_row_value(row, field_by_header, "vodSeriesId (SKU)")),
            ]
            if key
        ]
    )


def _child_series_context_keys(row: dict[str, Any], field_by_header: dict[str, TargetField]) -> list[str]:
    return _dedupe(
        [
            key
            for key in [
                _series_sku_context_key(_row_value(row, field_by_header, "vodSeriesId (SKU)")),
                _series_title_context_key(_row_value(row, field_by_header, "titleSeries")),
                _series_title_context_key(_row_value(row, field_by_header, "titleVod")),
            ]
            if key
        ]
    )


def _series_title_context_key(value: Any) -> str | None:
    text_key = _text_key(value)
    return f"title:{text_key}" if text_key else None


def _series_sku_context_key(value: Any) -> str | None:
    sku = format_sku_value("idSku", value)
    return f"sku:{sku}" if sku else None


def _content_type(row: dict[str, Any], field_by_header: dict[str, TargetField]) -> str:
    return _normalize_content_type(_row_value(row, field_by_header, "contentType"))


def _normalize_content_type(value: Any) -> str:
    text = str(value or "").strip().lower()
    if text in {"tvshow", "tv show", "show", "series", "podcast"}:
        return "series"
    if text in {"season"}:
        return "season"
    if text in {"episode", "episodic"}:
        return "episode"
    if text in {"movie", "film", "extra movie", "extra\nmovie"}:
        return "movie"
    if "episode" in text:
        return "episode"
    if "season" in text:
        return "season"
    if "series" in text or "show" in text or "podcast" in text:
        return "series"
    if "movie" in text:
        return "movie"
    return text


def _is_series_record(record: MetadataSmartSheetRecord) -> bool:
    return record.content_type == "series"


def _is_season_record(record: MetadataSmartSheetRecord) -> bool:
    return record.content_type == "season" and bool(record.series_key and record.season_key)


def _is_episode_record(record: MetadataSmartSheetRecord) -> bool:
    return record.content_type == "episode" and bool(record.series_key and record.season_key and record.episode_key)


def _series_season_key(series_key: str | None, season_key: str | None) -> str | None:
    return f"{series_key}|{season_key}" if series_key and season_key else None


def _series_episode_key(series_key: str | None, season_key: str | None, episode_key: str | None) -> str | None:
    return f"{series_key}|{season_key}|{episode_key}" if series_key and season_key and episode_key else None


def _short_description(record: MetadataSmartSheetRecord | None) -> Any:
    if record is None:
        return None
    return _record_value(record.data, ["Short Description [110 Characters]", "Short Description"])


def _split_values(value: Any) -> list[str]:
    if _is_blank(value):
        return []
    return [part.strip() for part in re.split(r";|,|\|", str(value)) if not _is_blank(part)]


def _year_from_value(value: Any) -> int | None:
    if isinstance(value, int) and 1900 <= value <= 2099:
        return value
    match = re.search(r"\b(19|20)\d{2}\b", str(value or ""))
    return int(match.group(0)) if match else None


def _normalize_rating(value: Any) -> str | None:
    if _is_blank(value):
        return None
    return normalize_rating_value("ratingTV", value)


def _normalize_drm_protected(value: Any) -> bool | None:
    if _is_blank(value):
        return None
    text = str(value).strip().lower()
    if text in {"yes", "y", "true", "1"}:
        return True
    return None


def _exact_key(value: Any) -> str | None:
    if _is_blank(value):
        return None
    return str(value).strip()


def _text_key(value: Any) -> str | None:
    if _is_blank(value):
        return None
    return re.sub(r"[^a-z0-9]+", "", str(value).strip().lower()) or None


def _number_key(value: Any) -> str | None:
    if _is_blank(value):
        return None
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    text = str(value).strip()
    if re.fullmatch(r"\d+(\.0+)?", text):
        return str(int(float(text)))
    return text


def _normalize_key(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value).lower())


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for value in values:
        if value not in seen:
            seen.add(value)
            output.append(value)
    return output


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        text = value.strip()
        return not text or text.lower() in {"n/a", "na", "none", "null", "tbd", "-"}
    return False
