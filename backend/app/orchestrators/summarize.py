"""Document/topic summarization orchestration (R2)."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator

from app.exceptions import AppError, NotFoundError, ValidationAppError
from app.interfaces import IDocumentParser, IDocumentRepository, ILLMClient
from app.orchestrators.rag_qa import build_context_block, format_source_label
from app.schemas.types import ChatMessage, ParsedSegment, QAEvent, ScoredChunk
from app.services.retrieval import RetrievalService

logger = logging.getLogger("rag_kb")

SUMMARIZE_SYSTEM_PROMPT = (
    "你是文档总结助手。请根据提供的资料写出结构清晰的中文摘要，"
    "包含核心要点，不要编造资料中不存在的内容。"
)


def build_summarize_user_content(
    chunks: list[ScoredChunk],
    *,
    topic: str | None = None,
) -> str:
    """Assemble source material for summarization."""
    context = build_context_block(chunks)
    if topic:
        return f"{context}\n\n总结主题：{topic}"
    return f"{context}\n\n请对上述资料生成摘要。"


def segments_to_context_block(segments: list[ParsedSegment], filename: str) -> str:
    """Build a simple context block from parsed file segments."""
    if not segments:
        return "资料：（无文本）"
    lines = ["资料："]
    for index, segment in enumerate(segments, start=1):
        source = format_source_label(filename, segment.position_meta)
        lines.append(f"  [{index}] (来源: {source}) {segment.text}")
    return "\n".join(lines)


class SummarizeOrchestrator:
    """Summarize by document id or topic via retrieval + LLM."""

    def __init__(
        self,
        retrieval: RetrievalService,
        llm_client: ILLMClient,
        document_repo: IDocumentRepository,
        document_parser: IDocumentParser,
        *,
        top_k: int | None = None,
    ) -> None:
        self._retrieval = retrieval
        self._llm = llm_client
        self._document_repo = document_repo
        self._parser = document_parser
        self._top_k = top_k

    def _resolve_chunks(
        self,
        *,
        document_id: str | None,
        topic: str | None,
    ) -> tuple[list[ScoredChunk], str | None]:
        if document_id:
            doc = next(
                (d for d in self._document_repo.list_documents() if d.id == document_id),
                None,
            )
            if doc is None:
                raise NotFoundError(
                    message="文档不存在",
                    detail=f"document_id={document_id}",
                )
            if not doc.file_path:
                raise ValidationAppError(message="文档尚未入库，无法总结")
            segments = self._parser.parse(doc.file_path)
            context_text = segments_to_context_block(segments, doc.filename)
            pseudo = ScoredChunk(
                chunk_id="doc-full",
                document_id=document_id,
                content=context_text,
                score=1.0,
                filename=doc.filename,
            )
            return [pseudo], topic
        if topic and topic.strip():
            chunks = self._retrieval.retrieve(topic.strip(), top_k=self._top_k)
            return chunks, topic.strip()
        raise ValidationAppError(message="请提供 document_id 或 topic")

    async def summarize_stream(
        self,
        *,
        document_id: str | None = None,
        topic: str | None = None,
    ) -> AsyncIterator[QAEvent]:
        """Stream summary tokens, then done."""
        try:
            chunks, subject = self._resolve_chunks(document_id=document_id, topic=topic)
            if document_id and chunks and chunks[0].chunk_id == "doc-full":
                user_content = f"{chunks[0].content}\n\n请对上述资料生成摘要。"
                if subject:
                    user_content = f"{chunks[0].content}\n\n总结主题：{subject}"
            else:
                user_content = build_summarize_user_content(chunks, topic=subject)

            messages = [
                ChatMessage(role="system", content=SUMMARIZE_SYSTEM_PROMPT),
                ChatMessage(role="user", content=user_content),
            ]
            parts: list[str] = []
            async for token in self._llm.chat_stream(messages):
                parts.append(token)
                yield QAEvent(event="token", delta=token)
            yield QAEvent(event="done", content="".join(parts))
            logger.info(
                "summarize_stream completed document_id=%s topic=%s",
                document_id,
                bool(topic),
            )
        except AppError as exc:
            yield QAEvent(event="error", code=exc.code, message=exc.message)
        except Exception:
            logger.exception("summarize_stream failed")
            yield QAEvent(
                event="error",
                code="external_service_error",
                message="总结失败，请稍后重试",
            )


def create_summarize_orchestrator(
    retrieval: RetrievalService,
    llm_client: ILLMClient,
    document_repo: IDocumentRepository,
    document_parser: IDocumentParser,
    *,
    top_k: int | None = None,
) -> SummarizeOrchestrator:
    """Build summarize orchestrator with injectable dependencies."""
    return SummarizeOrchestrator(
        retrieval=retrieval,
        llm_client=llm_client,
        document_repo=document_repo,
        document_parser=document_parser,
        top_k=top_k,
    )
