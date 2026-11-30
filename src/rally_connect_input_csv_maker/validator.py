from __future__ import annotations

import csv
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .mapper import (
    ALWAYS_WARNING_REQUIRED_FIELDS,
    MappingRules,
    MappingWarning,
    TargetField,
    validate_max_lengths,
    validate_genre_main_values,
    validate_metadata_presence_fields,
    validate_required_fields,
    validate_sku_identifier_fields,
)


@dataclass(frozen=True)
class CsvValidationResult:
    row_count: int
    column_count: int
    warnings: list[MappingWarning]
    schema_warning_count: int
    content_warning_count: int


def validate_output_csv(csv_path: Path, fields: list[TargetField], rules: MappingRules) -> CsvValidationResult:
    path = csv_path.expanduser().resolve()
    if path.suffix.lower() != ".csv":
        raise ValueError("Validator accepts CSV files only.")

    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.reader(handle)
        try:
            raw_headers = next(reader)
        except StopIteration as exc:
            raise ValueError("CSV is empty.") from exc

        headers = _trim_trailing_blank_headers([str(header).strip() for header in raw_headers])
        schema_warnings = _validate_headers(path, headers, fields, rules)
        rows: list[dict[str, Any]] = []

        for source_row_number, raw_row in enumerate(reader, start=2):
            if not _has_values(raw_row):
                continue
            output_row_number = len(rows) + 1
            if len(raw_row) > len(headers) and _has_values(raw_row[len(headers) :]):
                schema_warnings.append(
                    MappingWarning(
                        row_number=output_row_number,
                        source_file=str(path),
                        source_row=str(source_row_number),
                        field="schema",
                        message=(
                            f"Data row has {len(raw_row)} columns but the header has {len(headers)}. "
                            "Extra nonblank values were ignored for validation."
                        ),
                    )
                )
            rows.append(_row_from_csv_values(path, source_row_number, output_row_number, headers, raw_row, fields))

    content_warnings = (
        validate_required_fields(rows, fields, rules)
        + validate_sku_identifier_fields(rows, fields)
        + validate_genre_main_values(rows, fields)
        + validate_metadata_presence_fields(rows, fields)
        + validate_max_lengths(rows, fields)
    )
    return CsvValidationResult(
        row_count=len(rows),
        column_count=len(headers),
        warnings=schema_warnings + content_warnings,
        schema_warning_count=len(schema_warnings),
        content_warning_count=len(content_warnings),
    )


def _validate_headers(
    path: Path,
    headers: list[str],
    fields: list[TargetField],
    rules: MappingRules,
) -> list[MappingWarning]:
    warnings: list[MappingWarning] = []
    expected_headers = [field.header for field in fields]
    actual_counts = Counter(header for header in headers if header)
    expected_counts = Counter(expected_headers)

    if not headers:
        return [
            _schema_warning(
                path,
                "CSV header row is empty. Upload an output CSV that uses the Rally Connect template columns.",
            )
        ]

    blank_columns = [str(index) for index, header in enumerate(headers, start=1) if not header]
    if blank_columns:
        warnings.append(
            _schema_warning(
                path,
                f"Blank column header(s) found at column(s): {_sample_text(blank_columns)}.",
            )
        )

    required_missing = [
        header
        for header in _required_schema_headers(fields, rules)
        if actual_counts[header] < expected_counts[header]
    ]
    if required_missing:
        warnings.append(
            _schema_warning(
                path,
                f"Missing required column(s): {_sample_text(required_missing)}.",
            )
        )

    missing_headers = _missing_headers(expected_headers, actual_counts)
    if missing_headers:
        warnings.append(
            _schema_warning(
                path,
                f"Missing template column(s): {_sample_text(missing_headers)}.",
            )
        )

    extra_headers = _extra_headers(headers, expected_counts)
    if extra_headers:
        warnings.append(
            _schema_warning(
                path,
                f"Unexpected column(s) not found in the Rally Connect template: {_sample_text(extra_headers)}.",
            )
        )

    if headers != expected_headers:
        warnings.append(
            _schema_warning(
                path,
                "CSV header order/count does not match the Rally Connect template. "
                f"{_first_mismatch_text(expected_headers, headers)}",
            )
        )
    return warnings


def _row_from_csv_values(
    path: Path,
    source_row_number: int,
    output_row_number: int,
    headers: list[str],
    raw_row: list[str],
    fields: list[TargetField],
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "_source_file": str(path),
        "_source_row": source_row_number,
        "_output_row": output_row_number,
    }
    for field in fields:
        row[field.key] = None

    fields_by_header_occurrence = {(field.header, field.occurrence): field for field in fields}
    seen_headers: Counter[str] = Counter()
    for column_index, header in enumerate(headers):
        if not header:
            continue
        seen_headers[header] += 1
        field = fields_by_header_occurrence.get((header, seen_headers[header]))
        if not field:
            continue
        value = raw_row[column_index] if column_index < len(raw_row) else None
        row[field.key] = value if not _is_blank(value) else None
    return row


def _required_schema_headers(fields: list[TargetField], rules: MappingRules) -> list[str]:
    template_headers = {field.header for field in fields}
    headers: list[str] = []
    seen: set[str] = set()
    for header in [*rules.required_fields, *ALWAYS_WARNING_REQUIRED_FIELDS]:
        if header not in template_headers or header in seen:
            continue
        seen.add(header)
        headers.append(header)
    return headers


def _missing_headers(expected_headers: list[str], actual_counts: Counter[str]) -> list[str]:
    seen: Counter[str] = Counter()
    missing: list[str] = []
    for header in expected_headers:
        seen[header] += 1
        if actual_counts[header] < seen[header]:
            missing.append(header)
    return missing


def _extra_headers(headers: list[str], expected_counts: Counter[str]) -> list[str]:
    seen: Counter[str] = Counter()
    extra: list[str] = []
    for header in headers:
        if not header:
            continue
        seen[header] += 1
        if seen[header] > expected_counts[header]:
            extra.append(header)
    return extra


def _first_mismatch_text(expected_headers: list[str], headers: list[str]) -> str:
    max_count = max(len(expected_headers), len(headers))
    for index in range(max_count):
        expected = expected_headers[index] if index < len(expected_headers) else "<no template column>"
        actual = headers[index] if index < len(headers) else "<missing column>"
        if expected != actual:
            return f"First mismatch at column {index + 1}: expected {expected!r}, found {actual!r}."
    return "No first mismatch could be identified."


def _schema_warning(path: Path, message: str) -> MappingWarning:
    return MappingWarning(
        row_number=0,
        source_file=str(path),
        source_row="1",
        field="schema",
        message=message,
    )


def _sample_text(values: list[str], limit: int = 20) -> str:
    if len(values) <= limit:
        return ", ".join(values)
    return f"{', '.join(values[:limit])}, ... (+{len(values) - limit} more)"


def _trim_trailing_blank_headers(headers: list[str]) -> list[str]:
    while headers and _is_blank(headers[-1]):
        headers.pop()
    return headers


def _has_values(values: list[Any]) -> bool:
    return any(not _is_blank(value) for value in values)


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and not value.strip():
        return True
    return False
