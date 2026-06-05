"""M6 document parser and chunking tests."""

from __future__ import annotations

from pathlib import Path

import fitz
import pytest
from docx import Document as DocxDocument
from openpyxl import Workbook
from pptx import Presentation

from app.config import get_settings
from app.dependencies import get_container
from app.exceptions import ValidationAppError
from app.interfaces import IDocumentParser
from app.schemas.types import ParsedSegment
from app.services.parser_langchain import (
    LangchainDocumentParser,
    chunk_segments,
    file_extension,
)


@pytest.fixture
def parser() -> LangchainDocumentParser:
    return LangchainDocumentParser()


@pytest.fixture
def samples_dir(tmp_path: Path) -> Path:
    """Create minimal sample files for each supported format."""
    # PDF
    pdf_doc = fitz.open()
    page = pdf_doc.new_page()
    page.insert_text((72, 72), "PDF page one")
    pdf_path = tmp_path / "sample.pdf"
    pdf_doc.save(str(pdf_path))
    pdf_doc.close()

    # Word
    docx = DocxDocument()
    docx.add_paragraph("First paragraph")
    docx.add_paragraph("Second paragraph")
    docx_path = tmp_path / "sample.docx"
    docx.save(str(docx_path))

    # PowerPoint
    prs = Presentation()
    slide_layout = prs.slide_layouts[1]
    slide1 = prs.slides.add_slide(slide_layout)
    slide1.shapes.title.text = "Slide title one"
    slide2 = prs.slides.add_slide(slide_layout)
    slide2.shapes.title.text = "Slide title two"
    pptx_path = tmp_path / "sample.pptx"
    prs.save(str(pptx_path))

    # Excel
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.title = "SheetA"
    sheet["A1"] = "header"
    sheet["A2"] = "row-two"
    xlsx_path = tmp_path / "sample.xlsx"
    workbook.save(str(xlsx_path))
    workbook.close()

    # Markdown
    md_path = tmp_path / "sample.md"
    md_path.write_text("# Title\n\nParagraph one.\n\nParagraph two.", encoding="utf-8")

    # Plain text
    txt_path = tmp_path / "sample.txt"
    txt_path.write_text("Line block one.\n\nLine block two.", encoding="utf-8")

    return tmp_path


def test_file_extension_normalizes_case() -> None:
    assert file_extension("Report.PDF") == ".pdf"


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("a.pdf", True),
        ("b.docx", True),
        ("c.pptx", True),
        ("d.xlsx", True),
        ("e.md", True),
        ("e.markdown", True),
        ("f.txt", True),
        ("g.csv", False),
        ("noext", False),
    ],
)
def test_supports_extensions(
    parser: LangchainDocumentParser, filename: str, expected: bool
) -> None:
    assert parser.supports(filename) is expected


def test_parse_pdf_returns_page_meta(parser: LangchainDocumentParser, samples_dir: Path) -> None:
    segments = parser.parse(str(samples_dir / "sample.pdf"))
    assert len(segments) >= 1
    assert all(seg.text.strip() for seg in segments)
    assert "page" in segments[0].position_meta


def test_parse_docx_returns_paragraph_meta(
    parser: LangchainDocumentParser, samples_dir: Path
) -> None:
    segments = parser.parse(str(samples_dir / "sample.docx"))
    assert len(segments) == 2
    assert segments[0].position_meta.get("paragraph") == 0
    assert "First" in segments[0].text


def test_parse_pptx_returns_slide_meta(parser: LangchainDocumentParser, samples_dir: Path) -> None:
    segments = parser.parse(str(samples_dir / "sample.pptx"))
    assert len(segments) == 2
    assert segments[0].position_meta.get("slide") == 1
    assert segments[1].position_meta.get("slide") == 2


def test_parse_xlsx_returns_sheet_and_row_meta(
    parser: LangchainDocumentParser,
    samples_dir: Path,
) -> None:
    segments = parser.parse(str(samples_dir / "sample.xlsx"))
    assert len(segments) >= 2
    assert segments[0].position_meta.get("sheet") == "SheetA"
    assert "row_start" in segments[0].position_meta
    assert "row_end" in segments[0].position_meta


def test_parse_markdown_returns_paragraph_meta(
    parser: LangchainDocumentParser, samples_dir: Path
) -> None:
    segments = parser.parse(str(samples_dir / "sample.md"))
    assert len(segments) >= 2
    assert segments[0].position_meta.get("paragraph") == 0


def test_parse_txt_returns_char_offsets(parser: LangchainDocumentParser, samples_dir: Path) -> None:
    segments = parser.parse(str(samples_dir / "sample.txt"))
    assert len(segments) == 2
    assert "char_start" in segments[0].position_meta
    assert "char_end" in segments[0].position_meta
    assert segments[0].position_meta["char_end"] > segments[0].position_meta["char_start"]


def test_parse_missing_file_raises(parser: LangchainDocumentParser, tmp_path: Path) -> None:
    with pytest.raises(ValidationAppError) as exc_info:
        parser.parse(str(tmp_path / "missing.pdf"))
    assert exc_info.value.code == "validation_error"


def test_parse_unsupported_extension_raises(
    parser: LangchainDocumentParser, tmp_path: Path
) -> None:
    bad = tmp_path / "data.csv"
    bad.write_text("a,b", encoding="utf-8")
    with pytest.raises(ValidationAppError):
        parser.parse(str(bad))


def test_chunk_segments_splits_long_text_and_keeps_meta() -> None:
    long_text = "段落" * 300
    segments = [
        ParsedSegment(text=long_text, position_meta={"page": 3}),
    ]
    chunks = chunk_segments(segments, chunk_size=100, chunk_overlap=10)
    assert len(chunks) > 1
    assert all(chunk.position_meta.get("page") == 3 for chunk in chunks)
    assert all(len(chunk.text) <= 100 for chunk in chunks)


def test_chunk_segments_empty_input() -> None:
    assert chunk_segments([]) == []


def test_chunk_segments_uses_settings_defaults() -> None:
    settings = get_settings()
    text = "x" * (settings.chunk_size * 3)
    segments = [
        ParsedSegment(text=text, position_meta={"paragraph": 0}),
    ]
    chunks = chunk_segments(
        segments,
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
    )
    assert len(chunks) >= 2


def test_parse_empty_txt_returns_no_segments(
    parser: LangchainDocumentParser,
    tmp_path: Path,
) -> None:
    empty = tmp_path / "empty.txt"
    empty.write_text("   \n\n  ", encoding="utf-8")
    assert parser.parse(str(empty)) == []


def test_parse_invalid_pptx_raises(parser: LangchainDocumentParser, tmp_path: Path) -> None:
    bad = tmp_path / "broken.pptx"
    bad.write_bytes(b"not-a-pptx")
    with pytest.raises(ValidationAppError) as exc_info:
        parser.parse(str(bad))
    assert "PPT" in exc_info.value.message


def test_chunk_segments_skips_blank_segments() -> None:
    segments = [
        ParsedSegment(text="   ", position_meta={"page": 1}),
        ParsedSegment(text="ok", position_meta={"page": 2}),
    ]
    chunks = chunk_segments(segments, chunk_size=512, chunk_overlap=0)
    assert len(chunks) == 1
    assert chunks[0].text == "ok"


def test_di_wires_document_parser() -> None:
    container = get_container()
    assert container.document_parser is not None
    assert isinstance(container.document_parser, IDocumentParser)
    assert container.document_parser.supports("notes.pdf")
