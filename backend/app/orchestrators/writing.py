"""Writing assistant orchestration (R3)."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator

from app.exceptions import AppError
from app.interfaces import ILLMClient
from app.orchestrators.rag_qa import build_context_block
from app.schemas.types import ChatMessage, QAEvent
from app.services.retrieval import RetrievalService

logger = logging.getLogger("rag_kb")

WRITING_SYSTEM_PROMPT = (
    "你是写作助手。请根据检索到的参考资料与用户写作要求，"
    "起草结构清晰的中文草稿。仅使用资料中的信息，不足处请说明而非编造。"
)


class WritingOrchestrator:
    """Retrieve relevant chunks and stream a writing draft."""

    def __init__(
        self,
        retrieval: RetrievalService,
        llm_client: ILLMClient,
        *,
        top_k: int | None = None,
    ) -> None:
        self._retrieval = retrieval
        self._llm = llm_client
        self._top_k = top_k

    async def write_stream(
        self,
        topic: str,
        requirements: str | None = None,
    ) -> AsyncIterator[QAEvent]:
        """Stream draft tokens, then done."""
        topic = topic.strip()
        if not topic:
            yield QAEvent(
                event="error",
                code="validation_error",
                message="写作主题不能为空",
            )
            return
        try:
            chunks = self._retrieval.retrieve(topic, top_k=self._top_k)
            context = build_context_block(chunks)
            req_block = (
                f"\n\n写作要求：{requirements.strip()}"
                if requirements and requirements.strip()
                else ""
            )
            user_content = (
                f"{context}\n\n写作主题：{topic}{req_block}\n\n请根据以上资料起草正文草稿。"
            )
            messages = [
                ChatMessage(role="system", content=WRITING_SYSTEM_PROMPT),
                ChatMessage(role="user", content=user_content),
            ]
            parts: list[str] = []
            async for token in self._llm.chat_stream(messages):
                parts.append(token)
                yield QAEvent(event="token", delta=token)
            yield QAEvent(event="done", content="".join(parts))
            logger.info("write_stream completed topic_len=%s", len(topic))
        except AppError as exc:
            yield QAEvent(event="error", code=exc.code, message=exc.message)
        except Exception:
            logger.exception("write_stream failed")
            yield QAEvent(
                event="error",
                code="external_service_error",
                message="写作失败，请稍后重试",
            )


def create_writing_orchestrator(
    retrieval: RetrievalService,
    llm_client: ILLMClient,
    *,
    top_k: int | None = None,
) -> WritingOrchestrator:
    """Build writing orchestrator with injectable dependencies."""
    return WritingOrchestrator(
        retrieval=retrieval,
        llm_client=llm_client,
        top_k=top_k,
    )
