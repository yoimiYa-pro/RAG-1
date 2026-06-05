"""OpenAI-compatible vision API describer (IM34, optional integration)."""

from __future__ import annotations

import base64

import fitz
from openai import OpenAI

from app.schemas.types import ParsedSegment

_VISION_PROMPT = (
    "请用简洁中文描述该图片或页面中的主要内容，包括图表、表格、示意图的关键信息，"
    "便于知识库检索。不要编造图中不存在的内容。"
)


class OpenAiCompatibleVisionDescriber:
    """Describe images via an OpenAI-compatible multimodal chat API."""

    def __init__(self, *, api_key: str, base_url: str, model: str) -> None:
        self._client = OpenAI(api_key=api_key, base_url=base_url)
        self._model = model

    def describe_image_bytes(
        self,
        image_bytes: bytes,
        *,
        mime_type: str = "image/png",
        hint: str = "",
    ) -> str:
        b64 = base64.standard_b64encode(image_bytes).decode("ascii")
        data_url = f"data:{mime_type};base64,{b64}"
        user_text = _VISION_PROMPT
        if hint:
            user_text = f"{hint}\n\n{_VISION_PROMPT}"
        response = self._client.chat.completions.create(
            model=self._model,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": user_text},
                        {"type": "image_url", "image_url": {"url": data_url}},
                    ],
                },
            ],
            max_tokens=512,
        )
        choice = response.choices[0] if response.choices else None
        if choice is None or choice.message.content is None:
            return ""
        return choice.message.content.strip()

    def describe_pdf_pages(self, file_path: str) -> list[ParsedSegment]:
        document = fitz.open(file_path)
        segments: list[ParsedSegment] = []
        try:
            for page_index in range(document.page_count):
                page = document[page_index]
                if page.get_text().strip():
                    continue
                pixmap = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                png_bytes = pixmap.tobytes("png")
                description = self.describe_image_bytes(
                    png_bytes,
                    mime_type="image/png",
                    hint=f"PDF 第 {page_index + 1} 页",
                )
                if description:
                    segments.append(
                        ParsedSegment(
                            text=f"[页面视觉描述] {description}",
                            position_meta={
                                "page": page_index + 1,
                                "multimodal": True,
                                "vision": True,
                            },
                        ),
                    )
        finally:
            document.close()
        return segments
