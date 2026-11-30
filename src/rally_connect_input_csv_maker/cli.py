from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

from .avails import apply_avails_dates, clear_avails_dates, validate_avails_parent_sku_conflicts
from .mapper import (
    apply_genre_main_normalization,
    apply_language_defaults,
    apply_premiere_year_fallback,
    apply_rating_defaults,
    extract_template_fields,
    load_mapping_rules,
    map_records,
    validate_max_lengths,
    validate_genre_main_values,
    validate_metadata_presence_fields,
    validate_required_fields,
    validate_sku_identifier_fields,
)
from .metadata_smart_sheet import apply_metadata_smart_sheet, load_metadata_smart_sheet_store
from .output_paths import build_output_paths
from .parent_rows import ensure_episode_parent_rows, normalize_parent_rows
from .readers import read_sources
from .schema import TEMPLATE_SHEET, bundled_template_path
from .workbook import write_csv, write_warning_report, write_workbook


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Build Rally Connect input workbook and CSV files.")
    parser.add_argument(
        "--input",
        "-i",
        action="append",
        required=True,
        help="WhatsOn input file. Repeat only for extra row-producing sources.",
    )
    parser.add_argument(
        "--avails",
        help="Optional Avails CSV/XLSX source used for VOD dates, retailer IDs, and parent SKU cross-references.",
    )
    parser.add_argument(
        "--metadata-smart-sheet",
        help="Optional Metadata Smart Sheet source that overrides selected metadata fields after all other enrichment.",
    )
    parser.add_argument("--template", default=str(bundled_template_path()), help="Rally Connect workbook template path.")
    parser.add_argument("--target-sheet", default=TEMPLATE_SHEET, help="Workbook sheet to fill.")
    parser.add_argument("--source-sheet", help="Optional source workbook sheet name. Defaults to all sheets.")
    parser.add_argument("--mapping", help="Optional custom mapping JSON file.")
    parser.add_argument(
        "--output-dir",
        default=str(Path.home() / "Downloads"),
        help="Folder for generated outputs when explicit paths are not supplied.",
    )
    parser.add_argument("--output-xlsx", help="Output workbook path.")
    parser.add_argument("--output-csv", help="Optional CSV output path using the target headers.")
    parser.add_argument("--report", help="Optional warning report CSV path.")
    parser.add_argument("--strict", action="store_true", help="Fail when required field warnings are produced.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    input_paths = [Path(path) for path in args.input]
    template_path = Path(args.template)
    generated_paths = build_output_paths(input_paths[0], Path(args.output_dir), timestamp=datetime.now())
    output_xlsx = Path(args.output_xlsx) if args.output_xlsx else generated_paths.workbook
    output_csv = Path(args.output_csv) if args.output_csv else generated_paths.csv
    report = Path(args.report) if args.report else generated_paths.warnings

    records = read_sources(input_paths, sheet_name=args.source_sheet)
    fields = extract_template_fields(template_path, sheet_name=args.target_sheet)
    rules = load_mapping_rules(Path(args.mapping) if args.mapping else None)

    rows, _ = map_records(records, fields, rules, validate=False)
    rows, parent_warnings = ensure_episode_parent_rows(rows, fields, rules)
    clear_avails_dates(rows, fields)
    avails_matches = apply_avails_dates(rows, fields, [Path(args.avails)] if args.avails else None)
    smart_sheet_store = load_metadata_smart_sheet_store([Path(args.metadata_smart_sheet)] if args.metadata_smart_sheet else None)
    smart_sheet_matches = apply_metadata_smart_sheet(rows, fields, smart_sheet_store)
    normalize_parent_rows(rows, fields)
    genre_normalizations = apply_genre_main_normalization(rows, fields)
    premiere_fallbacks = apply_premiere_year_fallback(rows, fields)
    language_defaults = apply_language_defaults(rows, fields)
    rating_defaults = apply_rating_defaults(rows, fields)
    warnings = (
        parent_warnings
        + validate_required_fields(rows, fields, rules)
        + validate_sku_identifier_fields(rows, fields)
        + validate_avails_parent_sku_conflicts(rows)
        + validate_genre_main_values(rows, fields)
        + validate_metadata_presence_fields(rows, fields)
        + validate_max_lengths(rows, fields)
    )
    if args.strict and warnings:
        raise ValueError(f"Mapping produced {len(warnings)} warning(s). See the report for details.")

    write_workbook(template_path, output_xlsx, rows, fields, sheet_name=args.target_sheet)
    write_csv(output_csv, rows, fields)
    write_warning_report(report, warnings)

    print(f"Read {len(records)} source record(s).")
    print(f"Avails date matches: {len(avails_matches)}")
    print(f"Metadata Smart Sheet matches: {len(smart_sheet_matches)}")
    print(f"Genre normalizations: {genre_normalizations}")
    print(f"Premiere year date fallbacks: {premiere_fallbacks}")
    print(f"Language defaults: {language_defaults}")
    print(f"Rating defaults: {rating_defaults}")
    print(f"Wrote workbook: {output_xlsx}")
    print(f"Wrote CSV: {output_csv}")
    print(f"Wrote warning report: {report}")
    print(f"Warnings: {len(warnings)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
