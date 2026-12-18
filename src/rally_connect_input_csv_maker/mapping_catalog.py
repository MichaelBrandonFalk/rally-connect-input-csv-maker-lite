from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from textwrap import wrap

from .avails import AVAILS_FIELD_ALIASES
from .mapper import MappingRules, TargetField, WHATSON_CAST_LIST_ALIASES, WHATSON_CATEGORY_ALIASES
from .metadata_smart_sheet import SMART_SHEET_TARGET_DETAILS
from .publish import ALL_ENDPOINT_HEADERS, PUBLISH_TYPES

AVAILS_DATE_HEADERS = {"assetVodStartDate", "assetVodEndDate"}
FINAL_LANGUAGE_DEFAULT_HEADERS = {"language", "languageSubtitle"}
FINAL_GENRE_NORMALIZATION_HEADERS = {"genreMain"}
FINAL_RATING_DEFAULT_HEADERS = {"ratingTV"}
CAST_LIST_OUTPUT_HEADERS = {
    "actorName1",
    "actorOrder1",
    "actorName2",
    "actorOrder2",
    "actorName3",
    "actorOrder3",
    "actorName4",
    "actorOrder4",
}
CATEGORY_LIST_OUTPUT_HEADERS = {"titleKeywords", "genreMain", "genreSub1", "genreSub2"}


def build_mapping_catalog(
    fields: list[TargetField],
    rules: MappingRules,
    source_headers: list[str] | None = None,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for field in fields:
        if field.occurrence != 1:
            continue
        aliases = [] if field.header in ALL_ENDPOINT_HEADERS else _aliases_for_field(field, rules)
        if aliases:
            rows.append(
                _row(
                    field.header,
                    1,
                    "WhatsOn and row-producing sources",
                    "Exact source headers and configured aliases are read first.",
                    _source_mapping_details(aliases, source_headers),
                )
            )
        if field.header in CAST_LIST_OUTPUT_HEADERS:
            rows.append(
                _row(
                    field.header,
                    1,
                    "WhatsOn Cast (sorted)",
                    _cast_list_behavior(field.header),
                    _source_mapping_details(WHATSON_CAST_LIST_ALIASES, source_headers),
                )
            )
        if field.header in CATEGORY_LIST_OUTPUT_HEADERS:
            rows.append(
                _row(
                    field.header,
                    1,
                    "WhatsOn category fields",
                    "Uses Category first; On-demand content categories is the fallback when Category is blank or absent.",
                    _source_mapping_details(WHATSON_CATEGORY_ALIASES, source_headers),
                )
            )

        if field.header in AVAILS_DATE_HEADERS:
            rows.append(
                _row(
                    field.header,
                    2,
                    "Avails input",
                    "Direct Avails match overrides VOD dates. Parent series and season rows roll up earliest matched episode dates.",
                    (
                        "ExternalReference, NewSku, CVP SKU, GUID, TMS, MediaGenix IDs, exact title, "
                        "or WhatsOn VOD ID SKU/VOD ID SKU CVP to Avails ALID"
                    ),
                )
            )
        elif field.header in AVAILS_FIELD_ALIASES:
            rows.append(
                _row(
                    field.header,
                    2,
                    "Avails input",
                    "Fills blank SKU fields after WhatsOn and before Metadata Smart Sheet.",
                    ", ".join(AVAILS_FIELD_ALIASES[field.header]),
                )
            )
        elif field.header == "idTMS":
            rows.append(
                _row(
                    field.header,
                    2,
                    "Avails input",
                    "Overrides with tab-specific Avails retailer IDs. Season rows stay blank.",
                    "Movies!RetailerID1, TV!RetailerEpisodeID1, TV!RetailerSeriesID",
                )
            )
        elif field.header == "idTMS_series":
            rows.append(
                _row(
                    field.header,
                    2,
                    "Avails input",
                    "Overrides episode and series/show rows from TV-tab series retailer IDs.",
                    "TV!RetailerSeriesID",
                )
            )

        if field.header in ALL_ENDPOINT_HEADERS:
            rows.append(
                _row(
                    field.header,
                    6,
                    "Home screen publish selection",
                    (
                        "Final pass fills selected endpoint fields with the selected publish kind. "
                        "Unselected endpoints stay blank. At startup, All except Truth is selected."
                    ),
                    f"{', '.join(PUBLISH_TYPES)}. Default selected endpoints: all except Truth.",
                )
            )

        if field.header in SMART_SHEET_TARGET_DETAILS:
            rows.append(
                _row(
                    field.header,
                    5,
                    "Metadata Smart Sheet",
                    "Optional final metadata override for selected fields only.",
                    (
                        f"{SMART_SHEET_TARGET_DETAILS[field.header]}. "
                        "Matches by External ID -> assetNameSDVI or New SKU -> idSku. "
                        "After a TVSHOW/PODCAST series row is matched, child seasons and episodes can match by parent SKU, Season, and Episode."
                    ),
                )
            )

        if field.header in FINAL_LANGUAGE_DEFAULT_HEADERS:
            rows.append(
                _row(
                    field.header,
                    5,
                    "Final pass default",
                    "Fills blank final values after source mapping and enrichment. Existing values are preserved.",
                    "en-US",
                )
            )

        if field.header in FINAL_GENRE_NORMALIZATION_HEADERS:
            rows.append(
                _row(
                    field.header,
                    7,
                    "Final pass normalization",
                    (
                        "After all source and enrichment passes, Animation and Kids are overwritten with For Kids. "
                        "Nonblank values outside the MGX Category Genre List 2026_11_11 produce a warning."
                    ),
                    "Animation -> For Kids; Kids -> For Kids; otherwise require an approved MGX category genre",
                )
            )

        if field.header in FINAL_RATING_DEFAULT_HEADERS:
            rows.append(
                _row(
                    field.header,
                    7,
                    "Final pass default",
                    "If ratingCSA, ratingMPA, and ratingTV are all blank after enrichment, ratingTV is set to tv-pg.",
                    "ratingCSA blank + ratingMPA blank + ratingTV blank -> ratingTV tv-pg",
                )
            )

        default = _default_for_field(field, rules)
        if default is not None:
            rows.append(_row(field.header, 5, "Default value", "Applied when no source filled the field.", default))

        if not any(row["Output Field"] == field.header for row in rows):
            rows.append(_row(field.header, 99, "Unmapped", "No built-in source is currently configured.", ""))
    return rows


def export_mapping_catalog(
    path: Path,
    fields: list[TargetField],
    rules: MappingRules,
    source_headers: list[str] | None = None,
) -> None:
    rows = build_mapping_catalog(fields, rules, source_headers=source_headers)
    workbook = Workbook()
    guide = workbook.active
    guide.title = "Read First"
    guide.append(["Rally Connect Input CSV Maker Lite", "Mapping guide"])
    guide.append(["Workflow", "WhatsOn -> Avails -> Metadata Smart Sheet -> final rules -> publish endpoints"])
    guide.append(["Field Guide", "One row per output field. Includes input aliases and transformations."])
    guide.append(["Source Priority", "Detailed source rules. Later passes may override earlier values only where stated."])
    guide.append(["Inputs", "Only uploaded files are used. No Connector or CVP databases are shipped or queried."])
    guide.append(["Avails", "VOD start/end dates come only from Avails. Parent dates roll up from matched episodes."])
    guide.append(["Smart Sheet", "Overrides only its approved fields on an unambiguous External ID or New SKU match."])
    guide.append(["Warnings", "Reports missing required metadata, invalid schema, identifiers, genres, countries, and long descriptions."])
    guide.append(["SourceMedia", "Uses uploaded source data only. No media path is inferred from a database."])
    summary = workbook.create_sheet("Field Guide")
    summary.append(["Output Field", "Source Order", "Input Fields / Values", "Transform / Formula"])
    for field in fields:
        if field.occurrence != 1:
            continue
        matches = [row for row in rows if row["Output Field"] == field.header]
        summary.append([
            field.header,
            "\n".join(dict.fromkeys(str(row["Source"]) for row in sorted(matches, key=lambda r: r["Priority"]))),
            "\n\n".join(dict.fromkeys(str(row["Details"]) for row in matches)),
            _transform_details(field.header),
        ])
    detail = workbook.create_sheet("Source Priority")
    headers = ["Output Field", "Priority", "Source", "Behavior", "Details", "Transform / Formula"]
    detail.append(headers)
    for row in rows:
        detail.append([row[header] for header in headers])
    for sheet, widths in [(guide, [30, 105]), (summary, [30, 32, 65, 65]), (detail, [30, 10, 30, 55, 65, 65])]:
        for index, width in enumerate(widths, 1):
            sheet.column_dimensions[get_column_letter(index)].width = width
        for cells in sheet:
            lines = 1
            for cell, width in zip(cells, widths):
                cell.font = Font(name="Calibri", size=12, color="17312D")
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                cell.fill = PatternFill("solid", fgColor="F0F6F5" if cell.row % 2 else "FFFFFF")
                count = sum(max(1, len(wrap(line, max(8, int(width * 0.85))))) for line in str(cell.value or "").split("\n"))
                lines = max(lines, count)
            sheet.row_dimensions[cells[0].row].height = max(30, lines * 17 + 12)
        for cell in sheet[1]:
            cell.font = Font(name="Calibri", size=13, bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="146D67")
        sheet.freeze_panes = "B2"
        sheet.sheet_view.showGridLines = False
        if sheet != guide:
            sheet.auto_filter.ref = sheet.dimensions
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
        sheet.page_setup.orientation = "landscape"
        sheet.page_setup.paperSize = sheet.PAPERSIZE_A3
        sheet.page_setup.fitToWidth = 1
        sheet.page_setup.fitToHeight = 0
        sheet.print_title_rows = "1:1"
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(path)


def _aliases_for_field(field: TargetField, rules: MappingRules) -> list[str]:
    aliases = [field.header]
    aliases.extend(rules.fields.get(field.key, []))
    aliases.extend(rules.fields.get(field.header, []))
    seen: set[str] = set()
    unique: list[str] = []
    for alias in aliases:
        if alias not in seen:
            seen.add(alias)
            unique.append(alias)
    return unique


def _source_mapping_details(aliases: list[str], source_headers: list[str] | None) -> str:
    alias_text = ", ".join(aliases)
    if source_headers is None:
        return alias_text

    matches = _matching_source_headers(aliases, source_headers)
    if matches:
        return f"Matched WhatsOn fields: {', '.join(matches)}. Aliases checked: {alias_text}"
    return f"No matching WhatsOn field found. Aliases checked: {alias_text}"


def _matching_source_headers(aliases: list[str], source_headers: list[str]) -> list[str]:
    alias_keys = {_normalize_key(alias) for alias in aliases}
    matched: list[str] = []
    for header in source_headers:
        if _normalize_key(header) in alias_keys:
            matched.append(header)
    return matched


def _normalize_key(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value).lower())


def _cast_list_behavior(header: str) -> str:
    match = re.search(r"(\d+)$", header)
    index = match.group(1) if match else ""
    if header.startswith("actorOrder"):
        return f"Fills {index} when actorName{index} is populated from the comma-separated Cast (sorted) value."
    return f"Uses comma-separated Cast (sorted) value {index}; only the first four cast names are used."


def _default_for_field(field: TargetField, rules: MappingRules) -> Any:
    if field.key in rules.defaults:
        return rules.defaults[field.key]
    return rules.defaults.get(field.header)


def _transform_details(field: str) -> str:
    if field == "premiereDate":
        return (
            "Final output is always YYYY-MM-DD. Parses YYYY-MM-DD, MM/DD/YYYY, MM/DD/YY, "
            "YYYY/MM/DD, and ISO date-time prefixes. A four-digit year becomes YYYY-01-01. "
            "Unparseable nonblank values are blanked so they can be corrected from warnings. "
            "If still blank, the final fallback can derive YYYY-01-01 from premiereYear or productionYear."
        )
    if field == "premiereYear":
        return (
            "Uses the mapped source value when present. If blank, derives the year from premiereDate; "
            "if premiereDate is blank too, productionYear can be copied as the final fallback."
        )
    if field == "productionYear":
        return "Preserves the mapped source year; used only as a final fallback for blank premiereYear and premiereDate."
    if field in AVAILS_DATE_HEADERS:
        return "Uses Avails only. Common date formats are normalized to YYYY-MM-DD when recognized."
    if field == "assetNameSDVI":
        return (
            "WhatsOn External reference maps directly with no exceptions. If no direct value exists, "
            "a fallback asset code may be generated from title/series text plus S##E## and truncated to 64 characters."
        )
    if field == "contentType":
        return (
            "Normalizes film/feature/program to movie, episode variants to episode, parent series to series, "
            "and WhatsOn Series rows with season data to season."
        )
    if field == "titleVod":
        return (
            "Uses direct title mapping for movies, episodes, and parent series rows. Season rows can be formed "
            "from the parent series title plus ' Season ' plus the season number when creating season placeholders."
        )
    if field == "titleEpisode":
        return "For episode rows, copies titleVod into titleEpisode when titleEpisode is blank."
    if field == "titleSeries":
        return "Uses the parent series title. Parent series rows also keep titleVod populated with the same series title."
    if field == "titleKeywords":
        return "Splits comma- or semicolon-separated inputs, trims each value, and outputs keywords separated by '; '."
    if field in {"genreMain", "genreSub1", "genreSub2"}:
        detail = (
            "Uses WhatsOn Category first and On-demand content categories as its fallback. "
            "Splits category/genre values on commas or semicolons and fills main/sub genres in order. "
            "For Kids is preferred when present; otherwise the first value from the MGX Category Genre List 2026_11_11 is used for genreMain. "
            "If genreMain is blank after enrichment and genreSub1 exists, genreMain is copied from genreSub1."
        )
        if field == "genreMain":
            detail += (
                " On the final pass, Animation and Kids are overwritten with For Kids, and values outside the MGX list warn."
            )
        return detail
    if field == "countryOrigin":
        return (
            "Normalizes recognized country names and aliases to MovieLabs ISO 3166 alpha-2 codes. "
            "Nonblank values that cannot be normalized to two letters remain warning-eligible."
        )
    if field in {"language", "languageSubtitle"}:
        return "Normalizes known language values to app syntax; if blank on the final pass, defaults to en-US."
    if field == "ratingTV":
        return (
            "Normalizes TV ratings to tv-g, tv-pg, tv-14, tv-ma, etc. A bare [FCC] placeholder is treated as blank. "
            "WhatsOn Parental rating and regulator (default regulator) is recognized as a ratingTV source. "
            "If ratingCSA, ratingMPA, and ratingTV are all blank on the final pass, "
            "ratingTV defaults to tv-pg."
        )
    if field in {"ratingMPA", "ratingCSA"}:
        return "Normalizes rating text by removing scheme labels/placeholders and lowercasing the rating value."
    if field in {"ratingTVAdvisory", "ratingMPAAdvisory", "ratingCSAAdvisory"}:
        return "Maps uploaded advisory fields directly when present."
    if field.startswith("actorName"):
        return (
            "From WhatsOn Cast (sorted), splits comma-separated cast and uses only the first four names. "
            "Smart Sheet people lists are also split into ordered name fields when available."
        )
    if field.startswith("actorOrder"):
        return "Fills the matching numeric order only when the corresponding actorName field is populated."
    if field in {"director1", "director2", "producer1", "producer2", "writer1", "writer2"}:
        return "Splits comma- or semicolon-separated people lists and keeps the first two ordered values for that role."
    if field in {"idMedia (MediaGenix)", "idProduct (MediaGenix)"}:
        return "Normalizes MPX/CVP URLs and numeric-looking values to the trailing numeric Media ID or Program ID."
    if is_sku_like_field(field):
        if field.endswith("_CVP"):
            return (
                "CVP SKU fields only accept CVP-shaped values such as M_..., S_..., S1_..., or S1_E...; "
                "TMS IDs, Retailer IDs, and non-CVP aliases are ignored."
            )
        return (
            "Non-CVP SKU fields preserve WhatsOn VOD ID SKU first and can fill from NewSku, "
            "ParentSeriesMediaID, UUIDs, or numeric SKU values. Parent season/series IDs are copied from related rows."
        )
    if field == "rightsDRMrequired":
        return (
            "Metadata Smart Sheet DRM Protected maps Yes to True; No or blank stays blank."
        )
    if field in ALL_ENDPOINT_HEADERS:
        return (
            "Selected endpoints get the publish type selected on the home screen. "
            "At startup, all endpoint fields except endpoint_Truth are selected. "
            "Unselected endpoints stay blank."
        )
    if field == "descriptionShort":
        return "Uses uploaded descriptions; matching Smart Sheet Short Description overrides. Values longer than 150 characters warn."
    if field in {"descriptionSeason", "descriptionSeries"}:
        return "Longer than 150 characters warns. Movie rows clear these fields because season/series descriptions do not apply."
    if field in {"studio", "productionCompany"}:
        return (
            "WhatsOn Production company (single) maps to both studio and productionCompany. "
            "Existing studio and production-company aliases remain supported."
        )
    if field == "seasonNumber":
        return "Converts numeric-looking values to an integer; season placeholder rows use the related season number."
    if field == "episodeAirOrder":
        return (
            "Uses WhatsOn Episode # first and Product code as its fallback. Converts numeric-looking values "
            "to an integer. When External reference ends in S<season>E<episode>, preserves a plain episode "
            "number or removes a season prefix only if the reference confirms the exact episode, including "
            "episodes 100 and above (S01E100 with 1100 becomes 100). Contradictory numbers are not guessed. "
            "Without that reference, legacy three-digit season/episode codes use their last two digits "
            "unless those digits are 00. Blank episode values warn."
        )
    return "No field-specific syntax transform beyond blank/null handling and source priority rules."


def is_sku_like_field(field: str) -> bool:
    return field in {
        "idSku",
        "idSku_CVP",
        "vodSeriesId (SKU)",
        "vodSeriesId (SKU)_CVP",
        "vodSeasonId (SKU)",
        "vodSeasonId (SKU)_CVP",
    }


def _row(
    field: str,
    priority: int,
    source: str,
    behavior: str,
    details: Any,
    transform: Any | None = None,
) -> dict[str, Any]:
    return {
        "Output Field": field,
        "Priority": priority,
        "Source": source,
        "Behavior": behavior,
        "Details": details,
        "Transform / Formula": _transform_details(field) if transform is None else transform,
    }
