"""Structured xlsx/pptx table parsing to Markdown (IM13)."""

from __future__ import annotations

from typing import Any

from openpyxl import load_workbook
from openpyxl.worksheet.worksheet import Worksheet
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.exc import PackageNotFoundError as PptxPackageNotFoundError
from pptx.table import Table as PptxTable

from app.exceptions import ValidationAppError
from app.schemas.types import ParsedSegment

MAX_TABLE_ROWS_PER_SEGMENT = 100
MAX_TABLE_COLS = 50


def escape_markdown_cell(value: str) -> str:
    """Escape pipe and newlines for Markdown table cells."""
    return value.replace("|", "\\|").replace("\n", " ").strip()


def grid_to_markdown_table(grid: list[list[str]]) -> str:
    """Convert a 2D string grid to a GitHub-flavored Markdown table."""
    if not grid:
        return ""
    width = min(MAX_TABLE_COLS, max(len(row) for row in grid))
    if width == 0:
        return ""
    normalized: list[list[str]] = []
    for row in grid:
        cells = [escape_markdown_cell(str(c)) for c in row[:width]]
        cells.extend([""] * (width - len(cells)))
        if any(cells):
            normalized.append(cells)
    if not normalized:
        return ""
    header = normalized[0]
    body = normalized[1:] if len(normalized) > 1 else []
    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join("---" for _ in header) + " |",
    ]
    for row in body:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def _trim_grid(grid: list[list[str]]) -> list[list[str]]:
    """Drop trailing empty rows and columns."""
    if not grid:
        return []
    last_row = -1
    for row_idx, row in enumerate(grid):
        if any(str(c).strip() for c in row):
            last_row = row_idx
    if last_row < 0:
        return []
    trimmed = grid[: last_row + 1]
    last_col = -1
    for col_idx in range(len(trimmed[0])):
        if any(str(row[col_idx]).strip() for row in trimmed if col_idx < len(row)):
            last_col = col_idx
    if last_col < 0:
        return []
    return [row[: last_col + 1] for row in trimmed]


def _xlsx_merged_ranges(worksheet: Worksheet) -> list[dict[str, int]]:
    merges: list[dict[str, int]] = []
    for merged in worksheet.merged_cells.ranges:
        merges.append(
            {
                "row_start": merged.min_row,
                "row_end": merged.max_row,
                "col_start": merged.min_col,
                "col_end": merged.max_col,
            },
        )
    return merges


def _xlsx_sheet_grid(worksheet: Worksheet) -> tuple[list[list[str]], list[dict[str, int]]]:
    merges = _xlsx_merged_ranges(worksheet)
    max_row = worksheet.max_row or 0
    max_col = min(worksheet.max_column or 0, MAX_TABLE_COLS)
    if max_row == 0 or max_col == 0:
        return [], merges
    grid: list[list[str]] = [["" for _ in range(max_col)] for _ in range(max_row)]
    for row_idx in range(1, max_row + 1):
        for col_idx in range(1, max_col + 1):
            cell = worksheet.cell(row=row_idx, column=col_idx)
            value = cell.value
            grid[row_idx - 1][col_idx - 1] = "" if value is None else str(value)
    for merge in merges:
        r1, r2 = merge["row_start"], merge["row_end"]
        c1, c2 = merge["col_start"], merge["col_end"]
        top_left = grid[r1 - 1][c1 - 1] if r1 <= len(grid) and c1 <= max_col else ""
        for r in range(r1, r2 + 1):
            for c in range(c1, c2 + 1):
                if 1 <= r <= len(grid) and 1 <= c <= max_col:
                    grid[r - 1][c - 1] = top_left
    return _trim_grid(grid), merges


def _segments_from_grid(
    grid: list[list[str]],
    *,
    base_meta: dict[str, Any],
    merges: list[dict[str, int]] | None = None,
) -> list[ParsedSegment]:
    if not grid:
        return []
    meta_base = dict(base_meta)
    if merges:
        meta_base["merges"] = merges
    segments: list[ParsedSegment] = []
    total_rows = len(grid)
    chunk_size = MAX_TABLE_ROWS_PER_SEGMENT
    for start in range(0, total_rows, chunk_size):
        chunk = grid[start : start + chunk_size]
        md = grid_to_markdown_table(chunk)
        if not md.strip():
            continue
        row_start = start + 1
        row_end = start + len(chunk)
        meta = {
            **meta_base,
            "row_start": row_start,
            "row_end": row_end,
            "col_start": 1,
            "col_end": len(chunk[0]) if chunk else 1,
            "structured_table": True,
        }
        segments.append(ParsedSegment(text=md, position_meta=meta))
    return segments


def parse_xlsx_structured(file_path: str) -> list[ParsedSegment]:
    """Parse workbook sheets as Markdown tables with merge metadata."""
    workbook = load_workbook(file_path, data_only=True)
    segments: list[ParsedSegment] = []
    try:
        for sheet_name in workbook.sheetnames:
            worksheet = workbook[sheet_name]
            grid, merges = _xlsx_sheet_grid(worksheet)
            segments.extend(
                _segments_from_grid(
                    grid,
                    base_meta={"sheet": sheet_name},
                    merges=merges or None,
                ),
            )
    finally:
        workbook.close()
    return segments


def _pptx_table_grid(table: PptxTable) -> list[list[str]]:
    rows = len(table.rows)
    cols = len(table.columns)
    if rows == 0 or cols == 0:
        return []
    grid = [["" for _ in range(cols)] for _ in range(rows)]
    for row_idx in range(rows):
        for col_idx in range(cols):
            cell = table.cell(row_idx, col_idx)
            grid[row_idx][col_idx] = (cell.text or "").strip()
    return _trim_grid(grid)


def _pptx_table_merges(table: PptxTable) -> list[dict[str, int]]:
    """Best-effort merge spans from python-pptx cell span attributes."""
    merges: list[dict[str, int]] = []
    rows = len(table.rows)
    cols = len(table.columns)
    covered: set[tuple[int, int]] = set()
    for row_idx in range(rows):
        for col_idx in range(cols):
            if (row_idx, col_idx) in covered:
                continue
            cell = table.cell(row_idx, col_idx)
            span_h = getattr(cell, "span_height", 1) or 1
            span_w = getattr(cell, "span_width", 1) or 1
            if span_h > 1 or span_w > 1:
                merges.append(
                    {
                        "row_start": row_idx + 1,
                        "row_end": row_idx + span_h,
                        "col_start": col_idx + 1,
                        "col_end": col_idx + span_w,
                    },
                )
            for r in range(row_idx, row_idx + span_h):
                for c in range(col_idx, col_idx + span_w):
                    covered.add((r, c))
    return merges


def parse_pptx_structured(file_path: str) -> list[ParsedSegment]:
    """Parse PPT tables as Markdown; non-table slide text kept as plain segments."""
    try:
        presentation = Presentation(file_path)
    except PptxPackageNotFoundError as exc:
        raise ValidationAppError(message="无法读取 PPT 文件", detail=str(exc)) from exc
    segments: list[ParsedSegment] = []
    for slide_number, slide in enumerate(presentation.slides, start=1):
        text_parts: list[str] = []
        table_index = 0
        for shape in slide.shapes:
            if shape.shape_type == MSO_SHAPE_TYPE.TABLE and shape.has_table:
                table_index += 1
                grid = _pptx_table_grid(shape.table)
                merges = _pptx_table_merges(shape.table)
                segments.extend(
                    _segments_from_grid(
                        grid,
                        base_meta={
                            "slide": slide_number,
                            "table_index": table_index,
                        },
                        merges=merges or None,
                    ),
                )
                continue
            text = getattr(shape, "text", None)
            if text and str(text).strip():
                text_parts.append(str(text).strip())
        if text_parts:
            segments.append(
                ParsedSegment(
                    text="\n".join(text_parts),
                    position_meta={"slide": slide_number},
                ),
            )
    return segments
