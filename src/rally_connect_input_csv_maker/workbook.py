from __future__ import annotations

import copy
import csv
from pathlib import Path

from openpyxl.cell.cell import MergedCell
from openpyxl import load_workbook

from .mapper import MappingWarning, TargetField
from .schema import DATA_START_ROW, EXCLUDED_OUTPUT_FIELDS, HEADER_ROW, TEMPLATE_SHEET


def write_workbook(
    template_path: Path,
    output_path: Path,
    rows: list[dict[str, object]],
    fields: list[TargetField],
    sheet_name: str = TEMPLATE_SHEET,
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    workbook = load_workbook(template_path)
    worksheet = workbook[sheet_name]

    _clear_data_area(worksheet)
    _write_rows(worksheet, rows, fields)
    _delete_excluded_output_columns(worksheet)
    workbook.save(output_path)


def write_csv(output_path: Path, rows: list[dict[str, object]], fields: list[TargetField]) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow([field.header for field in fields])
        for row in rows:
            writer.writerow([row.get(field.key) for field in fields])


def write_warning_report(output_path: Path, warnings: list[MappingWarning]) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["output_row", "source_file", "source_row", "field", "message"])
        for warning in warnings:
            writer.writerow(
                [
                    warning.row_number,
                    warning.source_file,
                    warning.source_row,
                    warning.field,
                    warning.message,
                ]
            )


def _clear_data_area(worksheet) -> None:
    for row in worksheet.iter_rows(
        min_row=DATA_START_ROW,
        max_row=worksheet.max_row,
        min_col=1,
        max_col=worksheet.max_column,
    ):
        for cell in row:
            if not isinstance(cell, MergedCell):
                cell.value = None


def _delete_excluded_output_columns(worksheet) -> None:
    columns_to_delete = [
        column_index
        for column_index in range(1, worksheet.max_column + 1)
        if str(worksheet.cell(HEADER_ROW, column_index).value or "").strip() in EXCLUDED_OUTPUT_FIELDS
    ]
    for column_index in reversed(columns_to_delete):
        worksheet.delete_cols(column_index)


def _write_rows(worksheet, rows: list[dict[str, object]], fields: list[TargetField]) -> None:
    style_row = DATA_START_ROW
    for row_offset, row in enumerate(rows):
        excel_row = DATA_START_ROW + row_offset
        _copy_row_style(worksheet, style_row, excel_row, fields)
        for field in fields:
            worksheet.cell(excel_row, field.column_index).value = row.get(field.key)


def _copy_row_style(worksheet, source_row: int, target_row: int, fields: list[TargetField]) -> None:
    if source_row == target_row:
        return
    worksheet.row_dimensions[target_row].height = worksheet.row_dimensions[source_row].height
    for field in fields:
        source = worksheet.cell(source_row, field.column_index)
        target = worksheet.cell(target_row, field.column_index)
        if isinstance(target, MergedCell):
            continue
        if source.has_style:
            target._style = copy.copy(source._style)
        if source.number_format:
            target.number_format = source.number_format
        if source.alignment:
            target.alignment = copy.copy(source.alignment)
        if source.protection:
            target.protection = copy.copy(source.protection)
