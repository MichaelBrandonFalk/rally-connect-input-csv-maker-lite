from __future__ import annotations

import csv
import json
from collections import deque
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

SUPPORTED_EXTENSIONS = {".csv", ".json", ".xlsx", ".xlsm"}


def read_sources(paths: list[Path], sheet_name: str | None = None) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for path in paths:
        records.extend(read_source(path, sheet_name=sheet_name))
    return records


def read_source(path: Path, sheet_name: str | None = None) -> list[dict[str, Any]]:
    path = path.expanduser().resolve()
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return _read_csv(path)
    if suffix in {".xlsx", ".xlsm"}:
        return _read_excel(path, sheet_name=sheet_name)
    if suffix == ".json":
        return _read_json(path)
    supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
    raise ValueError(f"Unsupported input file type for {path}. Supported: {supported}")


def read_source_headers(path: Path, sheet_name: str | None = None) -> list[str]:
    path = path.expanduser().resolve()
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return _read_csv_headers(path)
    if suffix in {".xlsx", ".xlsm"}:
        return _read_excel_headers(path, sheet_name=sheet_name)
    if suffix == ".json":
        records = _read_json(path)
        return _unique_headers(key for record in records for key in record if not key.startswith("_source_"))
    supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
    raise ValueError(f"Unsupported input file type for {path}. Supported: {supported}")


def _read_csv(path: Path) -> list[dict[str, Any]]:
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        records: list[dict[str, Any]] = []
        for row_number, row in enumerate(reader, start=2):
            if not _has_values(row.values()):
                continue
            record = {key or "": value for key, value in row.items()}
            record["_source_file"] = str(path)
            record["_source_row"] = row_number
            records.append(record)
    return records


def _read_csv_headers(path: Path) -> list[str]:
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        return _unique_headers(reader.fieldnames or [])


def _read_excel(path: Path, sheet_name: str | None = None) -> list[dict[str, Any]]:
    workbook = load_workbook(path, data_only=True, read_only=True)
    sheet_names = [sheet_name] if sheet_name else workbook.sheetnames
    records: list[dict[str, Any]] = []

    for name in sheet_names:
        if name not in workbook.sheetnames:
            raise ValueError(f"Sheet {name!r} was not found in {path}")
        worksheet = workbook[name]
        rows = list(worksheet.iter_rows(values_only=True))
        if not rows:
            continue
        header_index = _detect_header_row(rows)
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
            if not record:
                continue
            record["_source_file"] = str(path)
            record["_source_sheet"] = name
            record["_source_row"] = offset
            records.append(record)
    workbook.close()
    return records


def _read_excel_headers(path: Path, sheet_name: str | None = None) -> list[str]:
    workbook = load_workbook(path, data_only=True, read_only=True)
    sheet_names = [sheet_name] if sheet_name else workbook.sheetnames
    headers: list[str] = []

    for name in sheet_names:
        if name not in workbook.sheetnames:
            raise ValueError(f"Sheet {name!r} was not found in {path}")
        worksheet = workbook[name]
        rows = list(worksheet.iter_rows(values_only=True))
        if not rows:
            continue
        header_index = _detect_header_row(rows)
        if header_index is None:
            continue
        headers.extend(_dedupe_headers(rows[header_index]))
    workbook.close()
    return _unique_headers(headers)


def _read_json(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)

    raw_records = _extract_json_records(data)
    records: list[dict[str, Any]] = []
    for index, raw_record in enumerate(raw_records, start=1):
        if not isinstance(raw_record, dict):
            raw_record = {"value": raw_record}
        record = _flatten_record(raw_record)
        if not _has_values(record.values()):
            continue
        record["_source_file"] = str(path)
        record["_source_row"] = index
        records.append(record)
    return records


def _detect_header_row(rows: list[tuple[Any, ...]]) -> int | None:
    best_index: int | None = None
    best_score = 0.0
    for index, row in enumerate(rows[:25]):
        labels = [str(value).strip() for value in row if value not in (None, "")]
        unique_labels = len(set(label.lower() for label in labels))
        score = len(labels) + (unique_labels * 0.25)
        if len(labels) >= 2 and score > best_score:
            best_index = index
            best_score = score
    return best_index


def _dedupe_headers(row: tuple[Any, ...]) -> list[str]:
    counts: dict[str, int] = {}
    headers: list[str] = []
    for index, value in enumerate(row, start=1):
        label = str(value).strip() if value not in (None, "") else f"column_{index}"
        counts[label] = counts.get(label, 0) + 1
        if counts[label] == 1:
            headers.append(label)
        else:
            headers.append(f"{label}__{counts[label]}")
    return headers


def _extract_json_records(data: Any) -> list[Any]:
    if isinstance(data, list):
        return data
    if not isinstance(data, dict):
        return [{"value": data}]

    candidates: deque[Any] = deque([data])
    while candidates:
        current = candidates.popleft()
        if isinstance(current, list) and current and all(isinstance(item, dict) for item in current):
            return current
        if isinstance(current, dict):
            candidates.extend(current.values())
        elif isinstance(current, list):
            candidates.extend(current)
    return [data]


def _flatten_record(record: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    flattened: dict[str, Any] = {}
    for key, value in record.items():
        label = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(value, dict):
            flattened.update(_flatten_record(value, label))
        elif isinstance(value, list):
            if all(not isinstance(item, (dict, list)) for item in value):
                flattened[label] = "; ".join(str(item) for item in value if item not in (None, ""))
            else:
                for index, item in enumerate(value, start=1):
                    if isinstance(item, dict):
                        flattened.update(_flatten_record(item, f"{label}.{index}"))
                    else:
                        flattened[f"{label}.{index}"] = item
        else:
            flattened[label] = value
    return flattened


def _has_values(values: Any) -> bool:
    return any(value not in (None, "") for value in values)


def _unique_headers(headers: Any) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for header in headers:
        if header in (None, ""):
            continue
        text = str(header)
        if text not in seen:
            seen.add(text)
            unique.append(text)
    return unique
