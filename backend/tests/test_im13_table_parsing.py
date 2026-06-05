"""IM13 structured xlsx/pptx table parsing tests."""

from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from pptx import Presentation
from pptx.util import Inches

from app.config import Settings, get_settings
from app.orchestrators.rag_qa import format_position_label
from app.services.parser_langchain import LangchainDocumentParser, create_document_parser
from app.services.table_parse import grid_to_markdown_table, parse_xlsx_structured


def test_grid_to_markdown_table_basic() -> None:
    md = grid_to_markdown_table([["Name", "Qty"], ["Apple", "3"]])
    assert md.startswith("| Name | Qty |")
    assert "---" in md
    assert "| Apple | 3 |" in md


def test_structured_xlsx_emits_markdown_and_meta(tmp_path: Path) -> None:
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.title = "Data"
    sheet["A1"] = "产品"
    sheet["B1"] = "数量"
    sheet["A2"] = "笔"
    sheet["B2"] = 10
    sheet.merge_cells("A2:B2")
    path = tmp_path / "table.xlsx"
    workbook.save(str(path))
    workbook.close()

    segments = parse_xlsx_structured(str(path))
    assert len(segments) == 1
    text = segments[0].text
    assert text.startswith("| ")
    assert "产品" in text
    assert "数量" in text
    meta = segments[0].position_meta
    assert meta.get("sheet") == "Data"
    assert meta.get("structured_table") is True
    assert meta.get("row_start") == 1
    assert meta.get("row_end") == 2
    assert meta.get("col_start") == 1
    assert meta.get("col_end") == 2
    merges = meta.get("merges")
    assert isinstance(merges, list)
    assert len(merges) >= 1


def test_parser_default_off_keeps_pipe_rows(tmp_path: Path) -> None:
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet["A1"] = "only"
    path = tmp_path / "legacy.xlsx"
    workbook.save(str(path))
    workbook.close()

    parser = LangchainDocumentParser(structured_table_parsing_enabled=False)
    segments = parser.parse(str(path))
    assert len(segments) == 1
    assert "|" not in segments[0].text or segments[0].text == "only"
    assert " | " in segments[0].text or segments[0].text == "only"


def test_parser_structured_on_emits_markdown_table(tmp_path: Path) -> None:
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet["A1"] = "H1"
    sheet["B1"] = "H2"
    sheet["A2"] = "v1"
    sheet["B2"] = "v2"
    path = tmp_path / "structured.xlsx"
    workbook.save(str(path))
    workbook.close()

    parser = LangchainDocumentParser(structured_table_parsing_enabled=True)
    segments = parser.parse(str(path))
    assert len(segments) == 1
    assert segments[0].text.startswith("| H1 | H2 |")
    assert segments[0].position_meta.get("structured_table") is True


def test_parser_structured_pptx_table_shape(tmp_path: Path) -> None:
    prs = Presentation()
    slide_layout = prs.slide_layouts[5]
    slide = prs.slides.add_slide(slide_layout)
    table_shape = slide.shapes.add_table(2, 2, Inches(1), Inches(1), Inches(4), Inches(1.5))
    table = table_shape.table
    table.cell(0, 0).text = "列A"
    table.cell(0, 1).text = "列B"
    table.cell(1, 0).text = "1"
    table.cell(1, 1).text = "2"
    path = tmp_path / "tables.pptx"
    prs.save(str(path))

    parser = LangchainDocumentParser(structured_table_parsing_enabled=True)
    segments = parser.parse(str(path))
    table_segments = [s for s in segments if s.position_meta.get("table_index")]
    assert len(table_segments) >= 1
    assert "| 列A | 列B |" in table_segments[0].text
    assert table_segments[0].position_meta.get("slide") == 1


def test_create_document_parser_structured_default_off() -> None:
    settings = Settings(structured_table_parsing_enabled=False)
    parser = create_document_parser(settings)
    assert parser._structured_table_parsing_enabled is False


def test_get_settings_structured_table_default_off() -> None:
    assert get_settings().structured_table_parsing_enabled is False


def test_format_position_label_structured_sheet() -> None:
    label = format_position_label(
        {
            "sheet": "Sheet1",
            "row_start": 1,
            "row_end": 5,
            "col_start": 1,
            "col_end": 3,
        },
    )
    assert "Sheet1" in label
    assert "行1-5" in label
    assert "列1-3" in label


def test_format_position_label_pptx_table() -> None:
    label = format_position_label(
        {"slide": 2, "table_index": 1, "row_start": 1, "row_end": 4},
    )
    assert "幻灯片2" in label
    assert "表1" in label
    assert "行1-4" in label
