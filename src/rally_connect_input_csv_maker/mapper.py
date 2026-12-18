from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from .countries import is_valid_alpha2_country_code, normalize_country_origin
from .genres import canonical_mgx_genre, normalize_genre_main, prioritize_mgx_category_parts
from .schema import (
    DEFAULT_VALUES,
    ENDPOINT_FIELDS,
    EXCLUDED_OUTPUT_FIELDS,
    FIELD_ALIASES,
    HEADER_ROW,
    REQUIRED_FIELDS,
    TEMPLATE_SHEET,
)
from .sku_rules import format_sku_value, is_allowed_sku_source_alias, is_sku_header

MAX_OUTPUT_TEXT_LENGTH = 150
LENGTH_WARNING_HEADERS = {"descriptionShort", "descriptionSeason", "descriptionSeries"}
MPX_ID_HEADERS = {"idMedia (MediaGenix)", "idProduct (MediaGenix)"}
NON_WARNING_REQUIRED_FIELDS = {"SourceMedia"}
ALWAYS_WARNING_REQUIRED_FIELDS = {"director1"}
RATING_PRESENCE_HEADERS = ("ratingCSA", "ratingMPA", "ratingTV")
METADATA_PRESENCE_WARNING_FIELDS = [
    "descriptionShort",
    "studio",
    "productionCompany",
    "countryOrigin",
    "productionYear",
    "premiereDate",
    "premiereYear",
]
EPISODE_METADATA_PRESENCE_WARNING_FIELDS = [
    "descriptionSeason",
    "descriptionSeries",
    "episodeAirOrder",
]
WHATSON_AVAILS_ALID_MATCH_ALIASES = {
    "_whatson_vod_id_sku": [
        "VOD ID SKU",
        "VOD ID (SKU)",
        "VOD IDSKU",
    ],
    "_whatson_vod_id_sku_cvp": [
        "VOD ID SKU CVP",
        "VOD ID SKU_CVP",
        "VOD ID (SKU)_CVP",
        "VOD ID CVP",
    ],
}
WHATSON_CAST_LIST_ALIASES = [
    "Cast (sorted)",
    "Cast sorted",
    "cast",
    "cast names",
    "actors",
    "principal cast",
    "principalcast",
    "actor names",
    "actornames",
]
WHATSON_CATEGORY_ALIASES = [
    "Category",
    "On-demand content categories",
]


@dataclass(frozen=True)
class TargetField:
    key: str
    header: str
    column_index: int
    occurrence: int = 1


@dataclass(frozen=True)
class MappingRules:
    fields: dict[str, list[str]]
    defaults: dict[str, Any]
    required_fields: list[str]


@dataclass(frozen=True)
class MappingWarning:
    row_number: int
    source_file: str
    source_row: str
    field: str
    message: str


def extract_template_fields(template_path: Path, sheet_name: str = TEMPLATE_SHEET) -> list[TargetField]:
    workbook = load_workbook(template_path, read_only=True, data_only=False)
    worksheet = workbook[sheet_name]
    counts: dict[str, int] = {}
    fields: list[TargetField] = []

    header_cells = next(worksheet.iter_rows(min_row=HEADER_ROW, max_row=HEADER_ROW), ())
    for column_index, cell in enumerate(header_cells, start=1):
        value = cell.value
        if value in (None, ""):
            continue
        header = str(value).strip()
        if header in EXCLUDED_OUTPUT_FIELDS:
            continue
        counts[header] = counts.get(header, 0) + 1
        occurrence = counts[header]
        key = header if occurrence == 1 else f"{header}__{occurrence}"
        fields.append(TargetField(key=key, header=header, column_index=column_index, occurrence=occurrence))
    workbook.close()
    return fields


def load_mapping_rules(path: Path | None = None) -> MappingRules:
    fields = {target: list(aliases) for target, aliases in FIELD_ALIASES.items()}
    defaults = dict(DEFAULT_VALUES)
    required_fields = list(REQUIRED_FIELDS)

    if path:
        with path.expanduser().open("r", encoding="utf-8") as handle:
            custom = json.load(handle)
        for target, aliases in custom.get("fields", {}).items():
            if isinstance(aliases, str):
                aliases = [aliases]
            fields.setdefault(target, [])
            fields[target].extend(str(alias) for alias in aliases)
        defaults.update(custom.get("defaults", {}))
        if custom.get("required_fields"):
            required_fields = [str(field) for field in custom["required_fields"]]

    return MappingRules(fields=fields, defaults=defaults, required_fields=required_fields)


def map_records(
    records: list[dict[str, Any]],
    fields: list[TargetField],
    rules: MappingRules,
    strict: bool = False,
    validate: bool = True,
) -> tuple[list[dict[str, Any]], list[MappingWarning]]:
    mapped_rows: list[dict[str, Any]] = []
    field_by_header = {field.header: field for field in fields if field.occurrence == 1}

    for output_row_number, record in enumerate(records, start=1):
        row: dict[str, Any] = {
            "_source_file": record.get("_source_file", ""),
            "_source_row": record.get("_source_row", ""),
            "_output_row": output_row_number,
        }
        normalized_record = {_normalize_key(key): value for key, value in record.items()}

        for field in fields:
            value = _lookup_value(field, normalized_record, rules)
            if _is_blank(value):
                value = _default_for(field, rules)
            row[field.key] = _format_value(field.header, value)

        episode_field = field_by_header.get("episodeAirOrder")
        if episode_field:
            reference = _lookup_value(TargetField("assetNameSDVI", "assetNameSDVI", 0), normalized_record, rules)
            row[episode_field.key] = _normalize_episode_air_order(row.get(episode_field.key), reference)

        _capture_whatson_avails_alid_values(row, normalized_record)
        _apply_computed_values(row, field_by_header, normalized_record)
        mapped_rows.append(row)

    warnings = validate_required_fields(mapped_rows, fields, rules) if validate else []

    if strict and warnings:
        raise ValueError(f"Mapping produced {len(warnings)} warning(s). See the report for details.")

    return mapped_rows, warnings


def validate_required_fields(
    rows: list[dict[str, Any]],
    fields: list[TargetField],
    rules: MappingRules,
) -> list[MappingWarning]:
    warnings: list[MappingWarning] = []
    field_by_header = {field.header: field for field in fields if field.occurrence == 1}
    for output_row_number, row in enumerate(rows, start=1):
        for required_field in _required_warning_fields(rules.required_fields):
            field = field_by_header.get(required_field)
            if not field:
                continue
            if _is_blank(row.get(field.key)):
                warnings.append(
                    MappingWarning(
                        row_number=output_row_number,
                        source_file=str(row.get("_source_file", "")),
                        source_row=str(row.get("_source_row", "")),
                        field=required_field,
                        message="Required field was not filled by source data, defaults, or computed values.",
                    )
                )
    return warnings


def validate_sku_identifier_fields(
    rows: list[dict[str, Any]],
    fields: list[TargetField],
) -> list[MappingWarning]:
    field_by_header = {field.header: field for field in fields if field.occurrence == 1}
    id_sku_field = field_by_header.get("idSku")
    id_sku_cvp_field = field_by_header.get("idSku_CVP")
    if not id_sku_field or not id_sku_cvp_field:
        return []

    warnings: list[MappingWarning] = []
    for output_row_number, row in enumerate(rows, start=1):
        if _is_blank(row.get(id_sku_field.key)) and _is_blank(row.get(id_sku_cvp_field.key)):
            warnings.append(
                MappingWarning(
                    row_number=output_row_number,
                    source_file=str(row.get("_source_file", "")),
                    source_row=str(row.get("_source_row", "")),
                    field="idSku/idSku_CVP",
                    message="Both idSku and idSku_CVP are blank. At least one SKU identifier should be supplied or matched.",
                )
            )
    return warnings


def validate_metadata_presence_fields(
    rows: list[dict[str, Any]],
    fields: list[TargetField],
) -> list[MappingWarning]:
    field_by_header = {field.header: field for field in fields if field.occurrence == 1}
    content_type_field = field_by_header.get("contentType")
    warnings: list[MappingWarning] = []

    for output_row_number, row in enumerate(rows, start=1):
        headers = list(METADATA_PRESENCE_WARNING_FIELDS)
        content_type = str(row.get(content_type_field.key) if content_type_field else "").strip().lower()
        if content_type == "episode":
            headers.extend(EPISODE_METADATA_PRESENCE_WARNING_FIELDS)

        for header in headers:
            field = field_by_header.get(header)
            if not field:
                continue
            if _is_blank(row.get(field.key)):
                warnings.append(
                    MappingWarning(
                        row_number=output_row_number,
                        source_file=str(row.get("_source_file", "")),
                        source_row=str(row.get("_source_row", "")),
                        field=header,
                        message="Field is missing after source mapping and enrichment.",
                    )
                )

        country_field = field_by_header.get("countryOrigin")
        if country_field:
            country_value = row.get(country_field.key)
            if not _is_blank(country_value) and not is_valid_alpha2_country_code(country_value):
                warnings.append(
                    MappingWarning(
                        row_number=output_row_number,
                        source_file=str(row.get("_source_file", "")),
                        source_row=str(row.get("_source_row", "")),
                        field="countryOrigin",
                        message="Country of Origin must be a two-letter MovieLabs ISO 3166 alpha-2 country code.",
                    )
                )

        rating_fields = [
            field_by_header[header]
            for header in RATING_PRESENCE_HEADERS
            if header in field_by_header
        ]
        if len(rating_fields) == len(RATING_PRESENCE_HEADERS) and all(
            _is_blank(row.get(field.key)) for field in rating_fields
        ):
            warnings.append(
                MappingWarning(
                    row_number=output_row_number,
                    source_file=str(row.get("_source_file", "")),
                    source_row=str(row.get("_source_row", "")),
                    field="ratingCSA/ratingMPA/ratingTV",
                    message="All rating fields are blank. Supply at least one of ratingCSA, ratingMPA, or ratingTV.",
                )
            )
    return warnings


def validate_genre_main_values(
    rows: list[dict[str, Any]],
    fields: list[TargetField],
) -> list[MappingWarning]:
    field_by_header = {field.header: field for field in fields if field.occurrence == 1}
    genre_main_field = field_by_header.get("genreMain")
    if not genre_main_field:
        return []

    warnings: list[MappingWarning] = []
    for output_row_number, row in enumerate(rows, start=1):
        value = row.get(genre_main_field.key)
        if _is_blank(value) or canonical_mgx_genre(value) is not None:
            continue
        warnings.append(
            MappingWarning(
                row_number=output_row_number,
                source_file=str(row.get("_source_file", "")),
                source_row=str(row.get("_source_row", "")),
                field="genreMain",
                message=(
                    f"Value {str(value).strip()!r} is not in the MGX Category Genre List 2026_11_11. "
                    "Review and replace it with an approved genre."
                ),
            )
        )
    return warnings


def _required_warning_fields(configured_required_fields: list[str]) -> list[str]:
    required_fields: list[str] = []
    seen: set[str] = set()
    for required_field in [*configured_required_fields, *ALWAYS_WARNING_REQUIRED_FIELDS]:
        if required_field in NON_WARNING_REQUIRED_FIELDS or required_field in seen:
            continue
        seen.add(required_field)
        required_fields.append(required_field)
    return required_fields


def validate_max_lengths(
    rows: list[dict[str, Any]],
    fields: list[TargetField],
    max_length: int = MAX_OUTPUT_TEXT_LENGTH,
) -> list[MappingWarning]:
    warnings: list[MappingWarning] = []
    for output_row_number, row in enumerate(rows, start=1):
        for field in fields:
            if field.header not in LENGTH_WARNING_HEADERS:
                continue
            value = row.get(field.key)
            if _is_blank(value):
                continue
            length = len(str(value))
            if length > max_length:
                warnings.append(
                    MappingWarning(
                        row_number=output_row_number,
                        source_file=str(row.get("_source_file", "")),
                        source_row=str(row.get("_source_row", "")),
                        field=field.header,
                        message=(
                            f"Value is {length} characters including spaces. "
                            f"Maximum recommended length is {max_length}; review and shorten if needed."
                        ),
                    )
                )
    return warnings


def apply_premiere_year_fallback(rows: list[dict[str, Any]], fields: list[TargetField]) -> int:
    field_by_header = {field.header: field for field in fields if field.occurrence == 1}
    premiere_date_field = field_by_header.get("premiereDate")
    premiere_year_field = field_by_header.get("premiereYear")
    production_year_field = field_by_header.get("productionYear")
    if not premiere_date_field or not premiere_year_field:
        return 0

    applied = 0
    for row in rows:
        if not _is_blank(row.get(premiere_date_field.key)):
            row[premiere_date_field.key] = normalize_premiere_date(row.get(premiere_date_field.key))

        if _is_blank(row.get(premiere_year_field.key)):
            year = _year_from_value(row.get(premiere_date_field.key))
            if _is_blank(year) and production_year_field:
                year = _year_from_value(row.get(production_year_field.key))
            if not _is_blank(year):
                row[premiere_year_field.key] = int(year)
                applied += 1

        if _is_blank(row.get(premiere_date_field.key)):
            year = _year_from_value(row.get(premiere_year_field.key))
            if _is_blank(year) and production_year_field:
                year = _year_from_value(row.get(production_year_field.key))
            if not _is_blank(year):
                row[premiere_date_field.key] = f"{int(year):04d}-01-01"
                applied += 1
    return applied


def apply_language_defaults(rows: list[dict[str, Any]], fields: list[TargetField]) -> int:
    field_by_header = {field.header: field for field in fields if field.occurrence == 1}
    language_fields = [
        field
        for header in ("language", "languageSubtitle")
        if (field := field_by_header.get(header)) is not None
    ]
    if not language_fields:
        return 0

    applied = 0
    for row in rows:
        for field in language_fields:
            if _is_blank(row.get(field.key)):
                row[field.key] = "en-US"
                applied += 1
    return applied


def apply_genre_main_normalization(rows: list[dict[str, Any]], fields: list[TargetField]) -> int:
    field_by_header = {field.header: field for field in fields if field.occurrence == 1}
    genre_main_field = field_by_header.get("genreMain")
    if not genre_main_field:
        return 0

    applied = 0
    for row in rows:
        value = row.get(genre_main_field.key)
        normalized = normalize_genre_main(value)
        if normalized != value:
            row[genre_main_field.key] = normalized
            applied += 1
    return applied


def apply_rating_defaults(rows: list[dict[str, Any]], fields: list[TargetField]) -> int:
    field_by_header = {field.header: field for field in fields if field.occurrence == 1}
    rating_tv_field = field_by_header.get("ratingTV")
    rating_fields = [
        field_by_header[header]
        for header in RATING_PRESENCE_HEADERS
        if header in field_by_header
    ]
    if not rating_tv_field or not rating_fields:
        return 0

    default_rating = normalize_rating_value("ratingTV", "tv-pg")
    applied = 0
    for row in rows:
        if all(_is_blank(row.get(field.key)) for field in rating_fields):
            row[rating_tv_field.key] = default_rating
            applied += 1
    return applied


def _lookup_value(field: TargetField, normalized_record: dict[str, Any], rules: MappingRules) -> Any:
    aliases = [field.key, field.header]
    aliases.extend(rules.fields.get(field.key, []))
    aliases.extend(rules.fields.get(field.header, []))
    if field.occurrence > 1:
        aliases.extend([field.header, field.header.replace("__", " ")])

    for alias in aliases:
        if not is_allowed_sku_source_alias(field.header, alias):
            continue
        value = normalized_record.get(_normalize_key(alias))
        if not _is_blank(value):
            return value
    return None


def _capture_whatson_avails_alid_values(row: dict[str, Any], normalized_record: dict[str, Any]) -> None:
    for row_key, aliases in WHATSON_AVAILS_ALID_MATCH_ALIASES.items():
        value = _first_lookup(normalized_record, aliases)
        if not _is_blank(value):
            row[row_key] = value


def _default_for(field: TargetField, rules: MappingRules) -> Any:
    if field.key in rules.defaults:
        return rules.defaults[field.key]
    return rules.defaults.get(field.header)


def _apply_computed_values(
    row: dict[str, Any],
    field_by_header: dict[str, TargetField],
    normalized_record: dict[str, Any],
) -> None:
    content_field = field_by_header.get("contentType")
    if content_field and not _is_blank(row.get(content_field.key)):
        row[content_field.key] = _normalize_content_type(row[content_field.key])

    content_type = row.get(content_field.key) if content_field else None
    season_field = field_by_header.get("seasonNumber")
    title_series_field = field_by_header.get("titleSeries")
    if (
        content_field
        and str(content_type).lower() == "series"
        and season_field
        and not _is_blank(row.get(season_field.key))
        and title_series_field
        and not _is_blank(row.get(title_series_field.key))
    ):
        row[content_field.key] = "season"
        content_type = "season"

    title_vod_field = field_by_header.get("titleVod")
    title_episode_field = field_by_header.get("titleEpisode")
    if (
        str(content_type).lower() == "episode"
        and title_vod_field
        and title_episode_field
        and _is_blank(row.get(title_episode_field.key))
    ):
        row[title_episode_field.key] = row.get(title_vod_field.key)

    _split_people(row, field_by_header, "director1", "director2")
    _split_people(row, field_by_header, "producer1", "producer2")
    _split_people(row, field_by_header, "writer1", "writer2")
    _fill_category(row, field_by_header, normalized_record)
    _fill_cast(row, field_by_header, normalized_record)
    _fill_rating(row, field_by_header, normalized_record)

    asset_field = field_by_header.get("assetNameSDVI")
    if asset_field and _is_blank(row.get(asset_field.key)):
        row[asset_field.key] = _generate_asset_name(row, field_by_header)

    premiere_year_field = field_by_header.get("premiereYear")
    premiere_date_field = field_by_header.get("premiereDate")
    if premiere_year_field and premiere_date_field and _is_blank(row.get(premiere_year_field.key)):
        row[premiere_year_field.key] = _year_from_value(row.get(premiere_date_field.key))


def _fill_rating(
    row: dict[str, Any],
    field_by_header: dict[str, TargetField],
    normalized_record: dict[str, Any],
) -> None:
    system = _first_lookup(normalized_record, ["rating system", "ratingsystem", "rating_system"])
    value = _first_lookup(normalized_record, ["rating value", "ratingvalue", "rating_value"])
    reason = _first_lookup(normalized_record, ["rating reason", "ratingreason", "rating_reason"])
    if _is_blank(system) or _is_blank(value):
        return

    system_normalized = str(system).lower()
    if "tv" in system_normalized:
        _set_if_blank(row, field_by_header, "ratingTV", value)
        _set_if_blank(row, field_by_header, "ratingTVAdvisory", reason)
    elif "mpa" in system_normalized or "mpaa" in system_normalized:
        _set_if_blank(row, field_by_header, "ratingMPA", value)
        _set_if_blank(row, field_by_header, "ratingMPAAdvisory", reason)
    elif "csa" in system_normalized:
        _set_if_blank(row, field_by_header, "ratingCSA", value)
        _set_if_blank(row, field_by_header, "ratingCSAAdvisory", reason)


def _fill_category(
    row: dict[str, Any],
    field_by_header: dict[str, TargetField],
    normalized_record: dict[str, Any],
) -> None:
    category = _first_lookup(normalized_record, WHATSON_CATEGORY_ALIASES)
    if _is_blank(category):
        return

    text = str(category).strip()
    _set_if_blank(row, field_by_header, "titleKeywords", text)

    parts = prioritize_mgx_category_parts(_split_names(text))[:3]
    for header, value in zip(["genreMain", "genreSub1", "genreSub2"], parts, strict=False):
        field = field_by_header.get(header)
        if not field:
            continue
        current = row.get(field.key)
        if _is_blank(current) or str(current).strip() == text:
            row[field.key] = _format_value(header, value)


def _fill_cast(
    row: dict[str, Any],
    field_by_header: dict[str, TargetField],
    normalized_record: dict[str, Any],
) -> None:
    cast_value = _first_lookup(
        normalized_record,
        WHATSON_CAST_LIST_ALIASES,
    )
    if _is_blank(cast_value):
        return
    names = _split_names(str(cast_value))[:4]
    for index, name in enumerate(names, start=1):
        _set_if_blank(row, field_by_header, f"actorName{index}", name)
        _set_if_blank(row, field_by_header, f"actorOrder{index}", index)


def _split_people(row: dict[str, Any], field_by_header: dict[str, TargetField], first: str, second: str) -> None:
    first_field = field_by_header.get(first)
    second_field = field_by_header.get(second)
    if not first_field or not second_field:
        return
    value = row.get(first_field.key)
    if _is_blank(value) or not _is_blank(row.get(second_field.key)):
        return
    names = _split_names(str(value))
    if len(names) > 1:
        row[first_field.key] = names[0]
        row[second_field.key] = names[1]


def _set_if_blank(row: dict[str, Any], field_by_header: dict[str, TargetField], header: str, value: Any) -> None:
    field = field_by_header.get(header)
    if field and _is_blank(row.get(field.key)) and not _is_blank(value):
        row[field.key] = _format_value(header, value)


def _first_lookup(normalized_record: dict[str, Any], aliases: list[str]) -> Any:
    for alias in aliases:
        value = normalized_record.get(_normalize_key(alias))
        if not _is_blank(value):
            return value
    return None


def _format_value(header: str, value: Any) -> Any:
    if _is_blank(value):
        return None
    if header in ENDPOINT_FIELDS:
        return None
    if is_sku_header(header):
        return format_sku_value(header, value)
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()

    if header in {"seasonNumber", "episodeAirOrder", "actorOrder1", "actorOrder2", "actorOrder3", "actorOrder4"}:
        number_value = _to_int_if_possible(value)
        return number_value
    if header == "premiereDate":
        return normalize_premiere_date(value)
    if header in {"assetVodStartDate", "assetVodEndDate", "Series_Release_Date"}:
        return _format_date_string(value)
    if header in MPX_ID_HEADERS:
        return normalize_mpx_id(value)
    if header in {"contentType"}:
        return _normalize_content_type(value)
    if header in {"language", "languageSubtitle"}:
        return _normalize_language(value)
    if header in {"ratingCSA", "ratingMPA", "ratingTV"}:
        return normalize_rating_value(header, value)
    if header == "countryOrigin":
        return normalize_country_origin(value)
    if header == "titleKeywords":
        return normalize_title_keywords(value)
    return value


def normalize_title_keywords(value: Any) -> str | None:
    if _is_blank(value):
        return None
    parts = [part.strip() for part in re.split(r"[;,]", str(value)) if part.strip()]
    return "; ".join(parts)


def normalize_mpx_id(value: Any) -> str | None:
    if _is_blank(value):
        return None
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float) and value.is_integer():
        return str(int(value))

    text = str(value).strip()
    if not text:
        return None
    if re.fullmatch(r"\d+\.0+", text):
        return str(int(float(text)))
    if re.fullmatch(r"\d+", text):
        return text

    # CVP/MPX exports commonly provide URL identifiers; the trailing numeric
    # segment is the Media ID or Program ID used by WhatsOn.
    match = re.search(r"(\d{6,})(?:\D*)$", text)
    return match.group(1) if match else text


def _format_date_string(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    stripped = value.strip()
    if not stripped:
        return None
    for pattern in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%Y/%m/%d"):
        try:
            return datetime.strptime(stripped, pattern).date().isoformat()
        except ValueError:
            continue
    return stripped


def normalize_premiere_date(value: Any) -> str | None:
    if _is_blank(value):
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, int):
        return f"{value:04d}-01-01" if 1000 <= value <= 9999 else None
    if isinstance(value, float) and value.is_integer():
        year = int(value)
        return f"{year:04d}-01-01" if 1000 <= year <= 9999 else None

    text = str(value).strip()
    if not text:
        return None
    if re.fullmatch(r"\d{4}", text):
        return f"{text}-01-01"

    iso_prefix = re.match(r"^(\d{4}-\d{2}-\d{2})(?:[T\s].*)?$", text)
    if iso_prefix and _is_valid_iso_date(iso_prefix.group(1)):
        return iso_prefix.group(1)

    for pattern in ("%m/%d/%Y", "%m/%d/%y", "%Y/%m/%d"):
        try:
            return datetime.strptime(text, pattern).date().isoformat()
        except ValueError:
            continue
    return None


def _is_valid_iso_date(value: str) -> bool:
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return False
    return True


def _normalize_content_type(value: Any) -> str:
    text = str(value).strip().lower()
    if text in {"episode", "episodic", "tv episode"}:
        return "episode"
    if text in {"movie", "film", "feature", "program"}:
        return "movie"
    if text in {"series", "parent series"}:
        return "series"
    if text == "season":
        return "season"
    if "episode" in text:
        return "episode"
    if "movie" in text or "feature" in text:
        return "movie"
    if "program" in text:
        return "movie"
    if "series" in text:
        return "series"
    return text


def _normalize_language(value: Any) -> Any:
    text = str(value).strip()
    normalized = text.lower()
    language_codes = {
        "english": "en-US",
        "eng": "en-US",
        "en": "en-US",
        "en-us": "en-US",
        "spanish": "es-US",
        "spa": "es-US",
        "es": "es-US",
        "es-us": "es-US",
    }
    return language_codes.get(normalized, text)


def normalize_rating_value(header: str, value: Any) -> str | None:
    text = str(value).strip()
    if not text:
        return None
    text = re.sub(r"\[[^\]]+\]", " ", text)
    text = re.sub(r"\b(?:fcc|mpaa|mpa|csa|ccnr|v-chip)\b", " ", text, flags=re.IGNORECASE)
    text = " ".join(text.split())
    if not text:
        return None
    normalized = text.lower()
    if header == "ratingTV":
        return _normalize_tv_rating(normalized)
    return normalized


def _normalize_tv_rating(value: str) -> str:
    text = re.sub(r"[\s_]+", "-", value.strip().lower())
    match = re.search(r"\btv-?(y7(?:-?fv)?|y|g|pg|14|ma)\b", text)
    if match:
        return _format_tv_rating_suffix(match.group(1))
    if re.fullmatch(r"y7(?:-?fv)?|y|g|pg|14|ma", text):
        return _format_tv_rating_suffix(text)
    return text


def _format_tv_rating_suffix(value: str) -> str:
    suffix = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    if suffix == "y7fv":
        suffix = "y7-fv"
    return f"tv-{suffix}"


def _generate_asset_name(row: dict[str, Any], field_by_header: dict[str, TargetField]) -> str | None:
    title = _row_value(row, field_by_header, "titleVod")
    series = _row_value(row, field_by_header, "titleSeries")
    episode_title = _row_value(row, field_by_header, "titleEpisode")
    season = _row_value(row, field_by_header, "seasonNumber")
    episode = _row_value(row, field_by_header, "episodeAirOrder")

    base = str(series or title or episode_title or "").strip()
    if not base:
        return None
    asset = _consonant_code(base)
    if not _is_blank(season) and not _is_blank(episode):
        asset = f"{asset}S{int(float(season)):02d}E{int(float(episode)):02d}"
    return asset[:64]


def _consonant_code(value: str) -> str:
    words = re.findall(r"[A-Za-z0-9]+", value)
    parts: list[str] = []
    for word in words:
        if word.isdigit():
            parts.append(word)
            continue
        chars = [word[0].upper()]
        chars.extend(char for char in word[1:] if char.lower() not in "aeiou")
        parts.append("".join(chars))
    return "".join(parts) or re.sub(r"[^A-Za-z0-9]", "", value)


def _row_value(row: dict[str, Any], field_by_header: dict[str, TargetField], header: str) -> Any:
    field = field_by_header.get(header)
    if not field:
        return None
    return row.get(field.key)


def _year_from_value(value: Any) -> int | None:
    if isinstance(value, (date, datetime)):
        return value.year
    if isinstance(value, int) and 1900 <= value <= 2099:
        return value
    if isinstance(value, float) and value.is_integer() and 1900 <= int(value) <= 2099:
        return int(value)
    if isinstance(value, str):
        match = re.search(r"\b(19|20)\d{2}\b", value)
        if match:
            return int(match.group(0))
    return None


def _split_names(value: str) -> list[str]:
    return [part.strip() for part in re.split(r";|,|\|", value) if part.strip()]


def _to_int_if_possible(value: Any) -> Any:
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        stripped = value.strip()
        if re.fullmatch(r"\d+(\.0+)?", stripped):
            return int(float(stripped))
    return value


def _normalize_episode_air_order(value: Any, reference: Any = None) -> Any:
    match = re.search(r"S(\d+)E(\d+)$", str(reference or "").strip(), re.IGNORECASE)
    if match:
        season, episode = (int(part) for part in match.groups())
        # Decode season-prefixed WhatsOn numbers only when the reference confirms them.
        encoded_values = {
            int(f"{season}{episode}"),
            int(f"{season}{episode:02d}"),
        }
        if isinstance(value, int) and (value == episode or value in encoded_values):
            return episode
        return value
    if isinstance(value, int) and 100 <= value <= 999 and value % 100:
        return value % 100
    return value


def _normalize_key(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value).lower())


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and not value.strip():
        return True
    return False
