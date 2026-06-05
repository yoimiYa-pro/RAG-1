"""IM12 scanned PDF detection and optional OCR tests."""

from __future__ import annotations

from pathlib import Path

import fitz
import pytest

from app.config import Settings, get_settings
from app.exceptions import ScannedPdfError
from app.schemas.types import ParsedSegment
from app.services.ocr_rapid import OcrDependencyMissingError, create_ocr_engine
from app.services.parser_langchain import LangchainDocumentParser, create_document_parser
from app.services.pdf_parse import extract_pdf_text_segments, pdf_has_extractable_text


class _FakeOcrEngine:
    def ocr_pdf(self, file_path: str) -> list[ParsedSegment]:
        return [
            ParsedSegment(
                text="识别出的文字",
                position_meta={"page": 1, "ocr": True},
            ),
        ]


def _write_blank_pdf(path: Path) -> None:
    """PDF with pages but no text layer (simulates scanned/blank pages)."""
    doc = fitz.open()
    doc.new_page()
    doc.new_page()
    doc.save(str(path))
    doc.close()


def _write_text_pdf(path: Path, text: str = "hello pdf") -> None:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    doc.save(str(path))
    doc.close()


def test_pdf_has_extractable_text_false_for_blank(tmp_path: Path) -> None:
    pdf_path = tmp_path / "blank.pdf"
    _write_blank_pdf(pdf_path)
    assert pdf_has_extractable_text(str(pdf_path)) is False
    assert extract_pdf_text_segments(str(pdf_path)) == []


def test_pdf_has_extractable_text_true_for_text_layer(tmp_path: Path) -> None:
    pdf_path = tmp_path / "text.pdf"
    _write_text_pdf(pdf_path)
    assert pdf_has_extractable_text(str(pdf_path)) is True


def test_scanned_pdf_raises_clear_error_when_ocr_off(tmp_path: Path) -> None:
    pdf_path = tmp_path / "scan.pdf"
    _write_blank_pdf(pdf_path)
    parser = LangchainDocumentParser(ocr_enabled=False)
    with pytest.raises(ScannedPdfError) as exc_info:
        parser.parse(str(pdf_path))
    assert exc_info.value.code == "validation_error"
    assert "扫描版" in exc_info.value.message or "文本层" in exc_info.value.message
    assert "OCR_ENABLED" in exc_info.value.message


def test_ocr_enabled_without_engine_raises_dependency(tmp_path: Path) -> None:
    pdf_path = tmp_path / "scan.pdf"
    _write_blank_pdf(pdf_path)
    parser = LangchainDocumentParser(ocr_enabled=True, ocr_engine=None)
    with pytest.raises(OcrDependencyMissingError) as exc_info:
        parser.parse(str(pdf_path))
    assert "rapidocr" in (exc_info.value.detail or "").lower()


def test_ocr_enabled_with_fake_engine_returns_text(tmp_path: Path) -> None:
    pdf_path = tmp_path / "scan.pdf"
    _write_blank_pdf(pdf_path)
    parser = LangchainDocumentParser(ocr_enabled=True, ocr_engine=_FakeOcrEngine())
    segments = parser.parse(str(pdf_path))
    assert len(segments) == 1
    assert segments[0].text == "识别出的文字"
    assert segments[0].position_meta.get("ocr") is True


def test_text_pdf_unchanged_when_ocr_off(tmp_path: Path) -> None:
    pdf_path = tmp_path / "text.pdf"
    _write_text_pdf(pdf_path, "layer text")
    parser = LangchainDocumentParser(ocr_enabled=False)
    segments = parser.parse(str(pdf_path))
    assert len(segments) == 1
    assert "layer text" in segments[0].text
    assert segments[0].position_meta.get("ocr") is None


def test_create_document_parser_default_off() -> None:
    settings = Settings(ocr_enabled=False)
    parser = create_document_parser(settings)
    assert parser._ocr_enabled is False
    assert parser._ocr_engine is None


def test_create_document_parser_ocr_on_without_optional_dep() -> None:
    settings = Settings(ocr_enabled=True)
    parser = create_document_parser(settings)
    assert parser._ocr_enabled is True
    assert create_ocr_engine() is None or parser._ocr_engine is not None


def test_get_settings_ocr_default_false() -> None:
    assert get_settings().ocr_enabled is False


@pytest.mark.integration
def test_rapid_ocr_on_blank_pdf_when_installed(tmp_path: Path) -> None:
    """Requires pip install -e \".[ocr]\" and pytest -m integration."""
    pytest.importorskip("rapidocr_onnxruntime")
    engine = create_ocr_engine()
    assert engine is not None
    pdf_path = tmp_path / "scan.pdf"
    _write_blank_pdf(pdf_path)
    segments = engine.ocr_pdf(str(pdf_path))
    assert isinstance(segments, list)
