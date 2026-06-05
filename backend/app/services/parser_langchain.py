"""LangChain-based document parser and text chunking (M6)."""

from __future__ import annotations

from pathlib import Path

from docx import Document as DocxDocument
from openpyxl import load_workbook
from pptx import Presentation
from pptx.exc import PackageNotFoundError as PptxPackageNotFoundError

from app.config import Settings, get_settings
from app.exceptions import ValidationAppError
from app.interfaces.ocr import IOcrEngine
from app.interfaces.vision import IVisionDescriber
from app.schemas.types import ParsedSegment
from app.services.chunk_strategy import DefaultChunkStrategy
from app.services.multimodal_parse import IMAGE_EXTENSIONS, parse_image_file
from app.services.ocr_rapid import create_ocr_engine
from app.services.pdf_parse import parse_pdf_with_optional_ocr
from app.services.table_parse import parse_pptx_structured, parse_xlsx_structured
from app.services.vision_llm import create_vision_describer

SUPPORTED_EXTENSIONS: frozenset[str] = frozenset(
    {".pdf", ".docx", ".pptx", ".xlsx", ".md", ".markdown", ".txt"}
)


def file_extension(filename: str) -> str:
    """Return lower-case extension including the dot."""
    return Path(filename).suffix.lower()


def chunk_segments(
    segments: list[ParsedSegment],
    *,
    chunk_size: int = 512,
    chunk_overlap: int = 64,
    source_filename: str | None = None,
) -> list[ParsedSegment]:
    """Split parsed segments (default strategy; IM11 uses injectable ``IChunkStrategy``)."""
    return DefaultChunkStrategy().chunk(
        segments,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        source_filename=source_filename,
    )


def _parse_pdf(
    file_path: str,
    *,
    ocr_enabled: bool = False,
    ocr_engine: IOcrEngine | None = None,
    multimodal_enabled: bool = False,
    vision_describer: IVisionDescriber | None = None,
) -> list[ParsedSegment]:
    return parse_pdf_with_optional_ocr(
        file_path,
        ocr_enabled=ocr_enabled,
        ocr_engine=ocr_engine,
        multimodal_enabled=multimodal_enabled,
        vision_describer=vision_describer,
    )


def _parse_docx(file_path: str) -> list[ParsedSegment]:
    document = DocxDocument(file_path)
    segments: list[ParsedSegment] = []
    for index, paragraph in enumerate(document.paragraphs):
        text = paragraph.text.strip()
        if text:
            segments.append(
                ParsedSegment(text=text, position_meta={"paragraph": index}),
            )
    return segments


def _parse_pptx(file_path: str) -> list[ParsedSegment]:
    try:
        presentation = Presentation(file_path)
    except PptxPackageNotFoundError as exc:
        raise ValidationAppError(message="无法读取 PPT 文件", detail=str(exc)) from exc
    segments: list[ParsedSegment] = []
    for slide_number, slide in enumerate(presentation.slides, start=1):
        parts: list[str] = []
        for shape in slide.shapes:
            text = getattr(shape, "text", None)
            if text and str(text).strip():
                parts.append(str(text).strip())
        if parts:
            segments.append(
                ParsedSegment(
                    text="\n".join(parts),
                    position_meta={"slide": slide_number},
                ),
            )
    return segments


def _parse_xlsx(file_path: str) -> list[ParsedSegment]:
    workbook = load_workbook(file_path, read_only=True, data_only=True)
    segments: list[ParsedSegment] = []
    try:
        for sheet_name in workbook.sheetnames:
            worksheet = workbook[sheet_name]
            for row_number, row in enumerate(worksheet.iter_rows(values_only=True), start=1):
                cells = [str(cell) for cell in row if cell is not None and str(cell).strip()]
                if not cells:
                    continue
                segments.append(
                    ParsedSegment(
                        text=" | ".join(cells),
                        position_meta={
                            "sheet": sheet_name,
                            "row_start": row_number,
                            "row_end": row_number,
                        },
                    ),
                )
    finally:
        workbook.close()
    return segments


def _parse_markdown(file_path: str) -> list[ParsedSegment]:
    content = Path(file_path).read_text(encoding="utf-8")
    blocks = [block.strip() for block in content.split("\n\n") if block.strip()]
    return [
        ParsedSegment(text=block, position_meta={"paragraph": index})
        for index, block in enumerate(blocks)
    ]


def _parse_txt(file_path: str) -> list[ParsedSegment]:
    content = Path(file_path).read_text(encoding="utf-8")
    if not content.strip():
        return []
    segments: list[ParsedSegment] = []
    search_from = 0
    for block in (part.strip() for part in content.split("\n\n") if part.strip()):
        start = content.find(block, search_from)
        if start < 0:
            start = search_from
        end = start + len(block)
        segments.append(
            ParsedSegment(
                text=block,
                position_meta={"char_start": start, "char_end": end},
            ),
        )
        search_from = end
    return segments


class LangchainDocumentParser:
    """Parse multi-format documents into ``ParsedSegment`` lists."""

    def __init__(
        self,
        *,
        ocr_enabled: bool = False,
        ocr_engine: IOcrEngine | None = None,
        structured_table_parsing_enabled: bool = False,
        multimodal_enabled: bool = False,
        vision_describer: IVisionDescriber | None = None,
    ) -> None:
        self._ocr_enabled = ocr_enabled
        self._ocr_engine = ocr_engine
        self._structured_table_parsing_enabled = structured_table_parsing_enabled
        self._multimodal_enabled = multimodal_enabled
        self._vision_describer = vision_describer

    def supports(self, filename: str) -> bool:
        ext = file_extension(filename)
        if ext in SUPPORTED_EXTENSIONS:
            return True
        return self._multimodal_enabled and ext in IMAGE_EXTENSIONS

    def parse(self, file_path: str) -> list[ParsedSegment]:
        path = Path(file_path)
        if not path.is_file():
            raise ValidationAppError(message="文件不存在", detail=file_path)
        ext = file_extension(path.name)
        allowed = SUPPORTED_EXTENSIONS | (
            IMAGE_EXTENSIONS if self._multimodal_enabled else frozenset()
        )
        if ext not in allowed:
            raise ValidationAppError(
                message="不支持的文件格式",
                detail=ext or "(无扩展名)",
            )
        if ext in IMAGE_EXTENSIONS:
            if not self._multimodal_enabled or self._vision_describer is None:
                from app.services.vision_llm import VisionDependencyMissingError

                raise VisionDependencyMissingError()
            return parse_image_file(file_path, vision_describer=self._vision_describer)
        if ext == ".pdf":
            return _parse_pdf(
                file_path,
                ocr_enabled=self._ocr_enabled,
                ocr_engine=self._ocr_engine,
                multimodal_enabled=self._multimodal_enabled,
                vision_describer=self._vision_describer,
            )
        if ext == ".docx":
            return _parse_docx(file_path)
        if ext == ".pptx":
            if self._structured_table_parsing_enabled:
                return parse_pptx_structured(file_path)
            return _parse_pptx(file_path)
        if ext == ".xlsx":
            if self._structured_table_parsing_enabled:
                return parse_xlsx_structured(file_path)
            return _parse_xlsx(file_path)
        if ext in {".md", ".markdown"}:
            return _parse_markdown(file_path)
        return _parse_txt(file_path)


def create_document_parser(settings: Settings | None = None) -> LangchainDocumentParser:
    """Factory: optional OCR (IM12) and vision (IM34) when enabled."""
    cfg = settings or get_settings()
    ocr_engine: IOcrEngine | None = None
    if cfg.ocr_enabled:
        ocr_engine = create_ocr_engine()
    vision_describer: IVisionDescriber | None = None
    if cfg.multimodal_enabled:
        vision_describer = create_vision_describer()
    return LangchainDocumentParser(
        ocr_enabled=cfg.ocr_enabled,
        ocr_engine=ocr_engine,
        structured_table_parsing_enabled=cfg.structured_table_parsing_enabled,
        multimodal_enabled=cfg.multimodal_enabled,
        vision_describer=vision_describer,
    )
