"""IM34 multimodal image/chart understanding tests (offline + optional integration)."""

from __future__ import annotations

from pathlib import Path

import fitz
import pytest
from httpx import AsyncClient

from app.config import Settings, get_settings, reset_settings
from app.exceptions import ScannedPdfError
from app.schemas.types import ParsedSegment
from app.services.multimodal_parse import enrich_pdf_with_visual_descriptions
from app.services.parser_langchain import LangchainDocumentParser, create_document_parser
from app.services.pdf_parse import parse_pdf_with_optional_ocr
from app.services.vision_llm import VisionDependencyMissingError, create_vision_describer


class _FakeVisionDescriber:
    def describe_image_bytes(
        self,
        image_bytes: bytes,
        *,
        mime_type: str = "image/png",
        hint: str = "",
    ) -> str:
        _ = image_bytes, mime_type, hint
        return "柱状图显示销售额逐月上升"

    def describe_pdf_pages(self, file_path: str) -> list[ParsedSegment]:
        return [
            ParsedSegment(
                text="[页面视觉描述] 整页图表",
                position_meta={"page": 1, "multimodal": True, "vision": True},
            ),
        ]


def _write_blank_pdf(path: Path) -> None:
    doc = fitz.open()
    doc.new_page()
    doc.save(str(path))
    doc.close()


def _write_text_pdf(path: Path, text: str = "hello pdf") -> None:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    doc.save(str(path))
    doc.close()


def test_multimodal_default_off() -> None:
    assert get_settings().multimodal_enabled is False
    assert create_vision_describer() is None


def test_multimodal_enabled_without_describer_raises(tmp_path: Path) -> None:
    pdf_path = tmp_path / "blank.pdf"
    _write_blank_pdf(pdf_path)
    parser = LangchainDocumentParser(multimodal_enabled=True, vision_describer=None)
    with pytest.raises(VisionDependencyMissingError):
        parser.parse(str(pdf_path))


def test_blank_pdf_multimodal_fake_vision(tmp_path: Path) -> None:
    pdf_path = tmp_path / "blank.pdf"
    _write_blank_pdf(pdf_path)
    parser = LangchainDocumentParser(
        multimodal_enabled=True,
        vision_describer=_FakeVisionDescriber(),
    )
    segments = parser.parse(str(pdf_path))
    assert len(segments) == 1
    assert "视觉描述" in segments[0].text
    assert segments[0].position_meta.get("multimodal") is True


def test_text_pdf_unchanged_when_multimodal_off(tmp_path: Path) -> None:
    pdf_path = tmp_path / "text.pdf"
    _write_text_pdf(pdf_path)
    parser = LangchainDocumentParser(multimodal_enabled=False)
    segments = parser.parse(str(pdf_path))
    assert len(segments) == 1
    assert "hello pdf" in segments[0].text
    assert segments[0].position_meta.get("multimodal") is None


def test_text_pdf_no_extra_vision_when_all_pages_have_text(tmp_path: Path) -> None:
    pdf_path = tmp_path / "text.pdf"
    _write_text_pdf(pdf_path)
    parser = LangchainDocumentParser(
        multimodal_enabled=True,
        vision_describer=_FakeVisionDescriber(),
    )
    segments = parser.parse(str(pdf_path))
    assert len(segments) == 1
    assert segments[0].position_meta.get("vision") is None


def test_multimodal_with_ocr_prefers_ocr_text(tmp_path: Path) -> None:
    pdf_path = tmp_path / "scan.pdf"
    _write_blank_pdf(pdf_path)

    class _OcrEngine:
        def ocr_pdf(self, file_path: str) -> list[ParsedSegment]:
            return [ParsedSegment(text="OCR文字", position_meta={"page": 1, "ocr": True})]

    parser = LangchainDocumentParser(
        ocr_enabled=True,
        ocr_engine=_OcrEngine(),
        multimodal_enabled=True,
        vision_describer=_FakeVisionDescriber(),
    )
    segments = parser.parse(str(pdf_path))
    assert any("OCR文字" in segment.text for segment in segments)
    assert all("视觉描述" not in segment.text for segment in segments if "OCR" in segment.text)


def test_parse_image_png(tmp_path: Path) -> None:
    image_path = tmp_path / "chart.png"
    image_path.write_bytes(
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01"
        b"\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
        b"\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4"
        b"\x00\x00\x00\x00IEND\xaeB`\x82",
    )
    parser = LangchainDocumentParser(
        multimodal_enabled=True,
        vision_describer=_FakeVisionDescriber(),
    )
    assert parser.supports("chart.png") is True
    segments = parser.parse(str(image_path))
    assert len(segments) == 1
    assert "图片视觉描述" in segments[0].text


def test_image_not_supported_when_multimodal_off() -> None:
    parser = LangchainDocumentParser(multimodal_enabled=False)
    assert parser.supports("chart.png") is False


def test_create_document_parser_multimodal_off() -> None:
    settings = Settings(multimodal_enabled=False)
    parser = create_document_parser(settings)
    assert parser._multimodal_enabled is False
    assert parser._vision_describer is None


def test_enrich_pdf_with_visual_descriptions(tmp_path: Path) -> None:
    pdf_path = tmp_path / "mixed.pdf"
    doc = fitz.open()
    doc.new_page()
    page2 = doc.new_page()
    page2.insert_text((72, 72), "page two text")
    doc.save(str(pdf_path))
    doc.close()
    base = [ParsedSegment(text="page two text", position_meta={"page": 2})]
    enriched = enrich_pdf_with_visual_descriptions(
        str(pdf_path),
        base,
        vision_describer=_FakeVisionDescriber(),
    )
    assert len(enriched) == 2
    assert enriched[1].position_meta.get("page") == 1


def test_parse_pdf_multimodal_off_still_raises_scanned(tmp_path: Path) -> None:
    pdf_path = tmp_path / "blank.pdf"
    _write_blank_pdf(pdf_path)
    with pytest.raises(ScannedPdfError):
        parse_pdf_with_optional_ocr(str(pdf_path), ocr_enabled=False, ocr_engine=None)


@pytest.mark.asyncio
async def test_feature_flags_multimodal_default_off(client: AsyncClient) -> None:
    response = await client.get("/api/config/features")
    assert response.status_code == 200
    assert response.json()["multimodal_enabled"] is False


@pytest.mark.asyncio
async def test_feature_flags_multimodal_when_enabled(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MULTIMODAL_ENABLED", "true")
    reset_settings()
    response = await client.get("/api/config/features")
    assert response.status_code == 200
    assert response.json()["multimodal_enabled"] is True


def test_openai_compatible_describer_mocked(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services.vision_openai import OpenAiCompatibleVisionDescriber

    class _Message:
        content = "折线图显示增长趋势"

    class _Choice:
        message = _Message()

    class _Response:
        choices = [_Choice()]

    class _Completions:
        @staticmethod
        def create(**_kwargs: object) -> _Response:
            return _Response()

    class _Chat:
        completions = _Completions()

    class _FakeOpenAI:
        def __init__(self, **_kwargs: object) -> None:
            self.chat = _Chat()

    monkeypatch.setattr("app.services.vision_openai.OpenAI", _FakeOpenAI)
    describer = OpenAiCompatibleVisionDescriber(
        api_key="test-key",
        base_url="http://localhost/v1",
        model="vision-test",
    )
    text = describer.describe_image_bytes(b"\x89PNG", mime_type="image/png")
    assert "折线图" in text


def test_effective_allowed_upload_mime_adds_images_when_multimodal_on() -> None:
    from app.config import effective_allowed_upload_mime

    off = Settings(multimodal_enabled=False)
    on = Settings(multimodal_enabled=True)
    assert "image/png" not in effective_allowed_upload_mime(off)
    assert "image/png" in effective_allowed_upload_mime(on)


def test_create_vision_describer_openai_with_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MULTIMODAL_ENABLED", "true")
    monkeypatch.setenv("MULTIMODAL_VISION_PROVIDER", "openai_compatible")
    monkeypatch.setenv("MULTIMODAL_VISION_API_KEY", "sk-test")
    reset_settings()
    describer = create_vision_describer()
    assert describer is not None
    reset_settings()


def test_create_vision_describer_openai_without_key_returns_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MULTIMODAL_ENABLED", "true")
    monkeypatch.setenv("MULTIMODAL_VISION_PROVIDER", "openai_compatible")
    monkeypatch.setenv("MULTIMODAL_VISION_API_KEY", "")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "")
    reset_settings()
    assert create_vision_describer() is None
    reset_settings()


@pytest.mark.integration
def test_openai_compatible_vision_when_configured(tmp_path: Path) -> None:
    """Requires MULTIMODAL_VISION_PROVIDER=openai_compatible and API key."""
    from app.config import reset_settings

    reset_settings()
    describer = create_vision_describer()
    if describer is None:
        pytest.skip("vision provider not configured")
    pdf_path = tmp_path / "blank.pdf"
    _write_blank_pdf(pdf_path)
    segments = parse_pdf_with_optional_ocr(
        str(pdf_path),
        ocr_enabled=False,
        ocr_engine=None,
        multimodal_enabled=True,
        vision_describer=describer,
    )
    assert segments
