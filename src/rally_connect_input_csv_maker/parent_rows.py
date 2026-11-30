from __future__ import annotations

import copy
import re
from typing import Any

from .mapper import MappingRules, MappingWarning, TargetField
from .schema import ENDPOINT_FIELDS
from .sku_rules import format_sku_value

AMBIGUOUS_SKU = object()

COPY_TO_PARENT_HEADERS = [
    "Grandfathered",
    "assetVodStartDate",
    "assetVodEndDate",
    "titleSeries",
    "IdGUID",
    "vodSeriesId (SKU)",
    "vodSeriesId (SKU)_CVP",
    "idTMS_series",
    "descriptionLong",
    "descriptionMedium",
    "descriptionShort",
    "descriptionSeason",
    "descriptionSeries",
    "studio",
    "productionCompany",
    "countryOrigin",
    "actorName1",
    "actorOrder1",
    "actorName2",
    "actorOrder2",
    "actorName3",
    "actorOrder3",
    "actorName4",
    "actorOrder4",
    "director1",
    "director2",
    "producer1",
    "producer2",
    "writer1",
    "writer2",
    "genreMain",
    "genreSub1",
    "genreSub2",
    "productionYear",
    "premiereDate",
    "premiereYear",
    "Series_Release_Date",
    "ratingCSA",
    "ratingCSAAdvisory",
    "ratingMPA",
    "ratingMPAAdvisory",
    "ratingTV",
    "ratingTVAdvisory",
    "language",
    "languageSubtitle",
    "rightsAllowDownload",
    "rightsDRMrequired",
    "rightsLicenseRightsDescription",
    "rightsLicenseType",
    "rightsPricingTier",
    "rightsTerritory",
    "mediaExpectedFormat",
    "titleKeywords",
]

SERIES_FORBIDDEN_SEASON_SKU_HEADERS = [
    "vodSeasonId (SKU)",
    "vodSeasonId (SKU)_CVP",
]

MOVIE_FORBIDDEN_PARENT_DESCRIPTION_HEADERS = [
    "descriptionSeason",
    "descriptionSeries",
]


def ensure_episode_parent_rows(
    rows: list[dict[str, Any]],
    fields: list[TargetField],
    rules: MappingRules,
) -> tuple[list[dict[str, Any]], list[MappingWarning]]:
    field_by_header = {field.header: field for field in fields if field.occurrence == 1}
    episode_groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    series_present: set[str] = set()
    season_present: set[tuple[str, str]] = set()

    for row in rows:
        content_type = str(_row_value(row, field_by_header, "contentType") or "").lower()
        series_title = _row_value(row, field_by_header, "titleSeries") or _row_value(row, field_by_header, "titleVod")
        season_number = _row_value(row, field_by_header, "seasonNumber")
        series_key = _norm(series_title)
        season_key = _season_key(season_number)

        if content_type == "series" and series_key:
            series_present.add(series_key)
        elif content_type == "season" and series_key and season_key:
            season_present.add((series_key, season_key))
        elif content_type == "episode" and series_key and season_key:
            episode_groups.setdefault((series_key, season_key), []).append(row)

    additions: list[dict[str, Any]] = []
    warnings: list[MappingWarning] = []
    for (series_key, season_key), episodes in episode_groups.items():
        representative = episodes[0]
        series_title = str(_row_value(representative, field_by_header, "titleSeries") or "").strip()
        season_number = _row_value(representative, field_by_header, "seasonNumber")

        if series_key not in series_present:
            row = _build_parent_row("series", representative, fields, field_by_header, rules, series_title, season_number)
            additions.append(row)
            series_present.add(series_key)
            warnings.append(_parent_warning(len(rows) + len(additions), row, "parentSeries", series_title))

        if (series_key, season_key) not in season_present:
            row = _build_parent_row("season", representative, fields, field_by_header, rules, series_title, season_number)
            additions.append(row)
            season_present.add((series_key, season_key))
            warnings.append(_parent_warning(len(rows) + len(additions), row, "parentSeason", f"{series_title} season {season_key}"))

    output_rows = rows + additions
    normalize_parent_rows(output_rows, fields)
    return output_rows, warnings


def normalize_parent_rows(rows: list[dict[str, Any]], fields: list[TargetField]) -> None:
    field_by_header = {field.header: field for field in fields if field.occurrence == 1}
    episode_groups: dict[tuple[str, str], list[dict[str, Any]]] = {}

    for row in rows:
        if _content_type(row, field_by_header) != "episode":
            continue
        series_key = _series_key(row, field_by_header)
        season_key = _season_key(_row_value(row, field_by_header, "seasonNumber"))
        if series_key and season_key:
            episode_groups.setdefault((series_key, season_key), []).append(row)

    _apply_whatson_parent_sku_relationships(rows, field_by_header)

    for row in rows:
        content_type = _content_type(row, field_by_header)
        if content_type not in {"series", "season"}:
            continue

        series_title = _parent_series_title(row, field_by_header, episode_groups)
        if not series_title:
            continue
        series_key = _norm(series_title)
        matching_episodes = [
            episode
            for (episode_series_key, _), episodes in episode_groups.items()
            if episode_series_key == series_key
            for episode in episodes
        ]

        _set(row, field_by_header, "titleSeries", series_title)
        _set(row, field_by_header, "titleEpisode", None)
        _set(row, field_by_header, "episodeAirOrder", None)

        if content_type == "series":
            _copy_blank_parent_values(row, matching_episodes, field_by_header)
            _set(row, field_by_header, "titleVod", series_title)
            _set(row, field_by_header, "seasonNumber", None)
            _set_parent_sku(row, matching_episodes, field_by_header, "vodSeriesId (SKU)", "idSku")
            _set_parent_sku(row, matching_episodes, field_by_header, "vodSeriesId (SKU)_CVP", "idSku_CVP")
            _mirror_parent_sku(row, field_by_header, "idSku", "vodSeriesId (SKU)")
            _mirror_parent_sku(row, field_by_header, "idSku_CVP", "vodSeriesId (SKU)_CVP")
            _format_existing_parent_sku(row, field_by_header, "idSku")
            _format_existing_parent_sku(row, field_by_header, "idSku_CVP")
        else:
            season_label = _season_key(_row_value(row, field_by_header, "seasonNumber"))
            if not season_label:
                continue
            season_episodes = episode_groups.get((series_key, season_label), [])
            _copy_blank_parent_values(row, season_episodes, field_by_header)
            _set(row, field_by_header, "titleVod", _season_title(series_title, season_label))
            _set_parent_sku(row, season_episodes, field_by_header, "vodSeasonId (SKU)", "idSku")
            _set_parent_sku(row, season_episodes, field_by_header, "vodSeasonId (SKU)_CVP", "idSku_CVP")
            _mirror_parent_sku(row, field_by_header, "idSku", "vodSeasonId (SKU)")
            _mirror_parent_sku(row, field_by_header, "idSku_CVP", "vodSeasonId (SKU)_CVP")
            _format_existing_parent_sku(row, field_by_header, "idSku")
            _format_existing_parent_sku(row, field_by_header, "idSku_CVP")
            _set(row, field_by_header, "idTMS", None)

    _clear_series_season_skus(rows, field_by_header)
    _clear_movie_parent_descriptions(rows, field_by_header)


def _build_parent_row(
    parent_type: str,
    representative: dict[str, Any],
    fields: list[TargetField],
    field_by_header: dict[str, TargetField],
    rules: MappingRules,
    series_title: str,
    season_number: Any,
) -> dict[str, Any]:
    row = {
        "_source_file": representative.get("_source_file", ""),
        "_source_row": representative.get("_source_row", ""),
        "_generated_parent": parent_type,
    }

    for field in fields:
        if field.header in ENDPOINT_FIELDS:
            row[field.key] = None
        elif field.header in rules.defaults:
            row[field.key] = copy.copy(rules.defaults[field.header])
        elif field.key in rules.defaults:
            row[field.key] = copy.copy(rules.defaults[field.key])
        else:
            row[field.key] = None

    for header in COPY_TO_PARENT_HEADERS:
        _set(row, field_by_header, header, _row_value(representative, field_by_header, header))

    _set(row, field_by_header, "contentType", parent_type)
    _set(row, field_by_header, "titleSeries", series_title)
    _set(row, field_by_header, "titleEpisode", None)
    _set(row, field_by_header, "episodeAirOrder", None)

    if parent_type == "series":
        _set(row, field_by_header, "assetNameSDVI", _series_asset_name(representative, field_by_header))
        _set(row, field_by_header, "titleVod", series_title)
        _set(row, field_by_header, "seasonNumber", None)
        _set(row, field_by_header, "idSku", _row_value(representative, field_by_header, "vodSeriesId (SKU)"))
        _set(row, field_by_header, "idSku_CVP", _row_value(representative, field_by_header, "vodSeriesId (SKU)_CVP"))
    else:
        season_label = _season_key(season_number)
        _set(row, field_by_header, "assetNameSDVI", _season_asset_name(representative, field_by_header, season_label))
        _set(row, field_by_header, "titleVod", _season_title(series_title, season_label))
        _set(row, field_by_header, "seasonNumber", season_number)
        _set(row, field_by_header, "idSku", _row_value(representative, field_by_header, "vodSeasonId (SKU)"))
        _set(row, field_by_header, "idSku_CVP", _row_value(representative, field_by_header, "vodSeasonId (SKU)_CVP"))
        _set(row, field_by_header, "idTMS", None)

    return row


def _apply_whatson_parent_sku_relationships(
    rows: list[dict[str, Any]],
    field_by_header: dict[str, TargetField],
) -> None:
    series_skus: dict[str, Any] = {}
    season_skus: dict[tuple[str, str], Any] = {}

    for row in rows:
        content_type = _content_type(row, field_by_header)
        if content_type == "series":
            _remember_related_sku(
                series_skus,
                _series_key(row, field_by_header),
                _whatson_parent_sku(row, field_by_header, "vodSeriesId (SKU)"),
            )
        elif content_type == "season":
            series_key = _series_key(row, field_by_header)
            season_key = _season_key(_row_value(row, field_by_header, "seasonNumber"))
            if series_key and season_key:
                _remember_related_sku(
                    season_skus,
                    (series_key, season_key),
                    _whatson_parent_sku(row, field_by_header, "vodSeasonId (SKU)"),
                )

    for row in rows:
        content_type = _content_type(row, field_by_header)
        if content_type not in {"episode", "season"}:
            continue
        series_key = _series_key(row, field_by_header)
        series_sku = _unique_related_sku(series_skus, series_key)
        _set_related_sku_if_blank(row, field_by_header, "vodSeriesId (SKU)", series_sku)

        if content_type != "episode":
            continue
        season_key = _season_key(_row_value(row, field_by_header, "seasonNumber"))
        season_sku = _unique_related_sku(season_skus, (series_key, season_key))
        _set_related_sku_if_blank(row, field_by_header, "vodSeasonId (SKU)", season_sku)


def _remember_related_sku(index: dict[Any, Any], key: Any, value: Any) -> None:
    if not key or _is_blank(value):
        return
    existing = index.get(key)
    if existing is None and key not in index:
        index[key] = value
    elif existing != value:
        index[key] = AMBIGUOUS_SKU


def _unique_related_sku(index: dict[Any, Any], key: Any) -> Any:
    value = index.get(key)
    return None if value is AMBIGUOUS_SKU else value


def _whatson_parent_sku(
    row: dict[str, Any],
    field_by_header: dict[str, TargetField],
    target_header: str,
) -> str | None:
    value = row.get("_whatson_vod_id_sku")
    if _is_blank(value):
        value = _row_value(row, field_by_header, "idSku")
    return format_sku_value(target_header, value)


def _set_related_sku_if_blank(
    row: dict[str, Any],
    field_by_header: dict[str, TargetField],
    target_header: str,
    value: Any,
) -> None:
    field = field_by_header.get(target_header)
    if field and _is_blank(row.get(field.key)) and not _is_blank(value):
        row[field.key] = value


def _copy_blank_parent_values(
    row: dict[str, Any],
    episodes: list[dict[str, Any]],
    field_by_header: dict[str, TargetField],
) -> None:
    if not episodes:
        return
    for header in COPY_TO_PARENT_HEADERS:
        field = field_by_header.get(header)
        if not field or not _is_blank(row.get(field.key)):
            continue
        value = _first_episode_value(episodes, field_by_header, header)
        if not _is_blank(value):
            row[field.key] = value


def _parent_warning(row_number: int, row: dict[str, Any], field: str, label: str) -> MappingWarning:
    return MappingWarning(
        row_number=row_number,
        source_file=str(row.get("_source_file", "")),
        source_row=str(row.get("_source_row", "")),
        field=field,
        message=f"Generated missing {field} placeholder row for {label}. Verify IDs and source media.",
    )


def _season_title(series_title: str, season_label: str) -> str:
    return f"{series_title} Season {season_label}".strip()


def _series_asset_name(row: dict[str, Any], field_by_header: dict[str, TargetField]) -> str | None:
    value = str(_row_value(row, field_by_header, "assetNameSDVI") or "")
    if value:
        return re.sub(r"S\d{1,2}E\d{1,3}$", "", value, flags=re.IGNORECASE)
    series_title = _row_value(row, field_by_header, "titleSeries")
    return _code(series_title)


def _season_asset_name(row: dict[str, Any], field_by_header: dict[str, TargetField], season_label: str) -> str | None:
    value = str(_row_value(row, field_by_header, "assetNameSDVI") or "")
    if value:
        stripped = re.sub(r"E\d{1,3}$", "", value, flags=re.IGNORECASE)
        if stripped != value:
            return stripped
    series = _series_asset_name(row, field_by_header)
    if series:
        return f"{series}S{int(float(season_label)):02d}" if str(season_label).isdigit() else f"{series}S{season_label}"
    return None


def _row_value(row: dict[str, Any], field_by_header: dict[str, TargetField], header: str) -> Any:
    field = field_by_header.get(header)
    if not field:
        return None
    return row.get(field.key)


def _set(row: dict[str, Any], field_by_header: dict[str, TargetField], header: str, value: Any) -> None:
    field = field_by_header.get(header)
    if field:
        row[field.key] = value


def _content_type(row: dict[str, Any], field_by_header: dict[str, TargetField]) -> str:
    return str(_row_value(row, field_by_header, "contentType") or "").strip().lower()


def _series_key(row: dict[str, Any], field_by_header: dict[str, TargetField]) -> str:
    return _norm(_row_value(row, field_by_header, "titleSeries") or _row_value(row, field_by_header, "titleVod"))


def _parent_series_title(
    row: dict[str, Any],
    field_by_header: dict[str, TargetField],
    episode_groups: dict[tuple[str, str], list[dict[str, Any]]],
) -> str:
    value = _row_value(row, field_by_header, "titleSeries") or _row_value(row, field_by_header, "titleVod")
    title = _strip_placeholder(value)
    if title:
        return title
    row_key = _series_key(row, field_by_header)
    for (series_key, _), episodes in episode_groups.items():
        if series_key == row_key and episodes:
            return str(_row_value(episodes[0], field_by_header, "titleSeries") or "").strip()
    return ""


def _strip_placeholder(value: Any) -> str:
    text = str(value or "").strip()
    text = re.sub(r"\s+Season\s+\d+\s+\(Season Placeholder\)\s*$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+\(Season\s+\d+\s+Placeholder\)\s*$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+Season\s+\d+\s*$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+\(Series Placeholder\)\s*$", "", text, flags=re.IGNORECASE)
    return text.strip()


def _set_parent_sku(
    row: dict[str, Any],
    episodes: list[dict[str, Any]],
    field_by_header: dict[str, TargetField],
    source_header: str,
    target_header: str,
) -> None:
    value = _row_value(row, field_by_header, source_header)
    if _is_blank(value):
        value = _first_episode_value(episodes, field_by_header, source_header)
    if not _is_blank(value):
        _set(row, field_by_header, target_header, format_sku_value(target_header, value))


def _format_existing_parent_sku(row: dict[str, Any], field_by_header: dict[str, TargetField], header: str) -> None:
    value = _row_value(row, field_by_header, header)
    if not _is_blank(value):
        _set(row, field_by_header, header, format_sku_value(header, value))


def _mirror_parent_sku(
    row: dict[str, Any],
    field_by_header: dict[str, TargetField],
    source_header: str,
    target_header: str,
) -> None:
    if not _is_blank(_row_value(row, field_by_header, target_header)):
        return
    value = _row_value(row, field_by_header, source_header)
    if not _is_blank(value):
        _set(row, field_by_header, target_header, format_sku_value(target_header, value))


def _clear_series_season_skus(
    rows: list[dict[str, Any]],
    field_by_header: dict[str, TargetField],
) -> None:
    for row in rows:
        if _content_type(row, field_by_header) != "series":
            continue
        for header in SERIES_FORBIDDEN_SEASON_SKU_HEADERS:
            _set(row, field_by_header, header, None)


def _clear_movie_parent_descriptions(
    rows: list[dict[str, Any]],
    field_by_header: dict[str, TargetField],
) -> None:
    for row in rows:
        if _content_type(row, field_by_header) != "movie":
            continue
        for header in MOVIE_FORBIDDEN_PARENT_DESCRIPTION_HEADERS:
            _set(row, field_by_header, header, None)


def _first_episode_value(
    episodes: list[dict[str, Any]],
    field_by_header: dict[str, TargetField],
    header: str,
) -> Any:
    for episode in episodes:
        value = _row_value(episode, field_by_header, header)
        if not _is_blank(value):
            return value
    return None


def _season_key(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    text = str(value).strip()
    if re.fullmatch(r"\d+(\.0+)?", text):
        return str(int(float(text)))
    return text


def _norm(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value or "").lower())


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and not value.strip():
        return True
    return False


def _code(value: Any) -> str | None:
    text = str(value or "")
    words = re.findall(r"[A-Za-z0-9]+", text)
    if not words:
        return None
    parts: list[str] = []
    for word in words:
        if word.isdigit():
            parts.append(word)
        else:
            parts.append(word[0].upper() + "".join(char for char in word[1:] if char.lower() not in "aeiou"))
    return "".join(parts)
