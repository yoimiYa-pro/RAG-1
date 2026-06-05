"""LLM-backed conversation context summarization (IM14)."""

from __future__ import annotations

import asyncio
import logging

from app.interfaces import ILLMClient
from app.orchestrators.conversation import IContextSummarizer
from app.schemas.types import ChatMessage, MessageRecord
from app.services.session_title import build_conversation_excerpt

logger = logging.getLogger(__name__)

SUMMARY_SYSTEM_PROMPT = (
    "你是会话摘要助手。将下列历史对话压缩为简洁中文摘要，"
    "保留关键事实、结论与用户偏好。只输出摘要正文，不要解释或标题。"
)


class LlmContextSummarizer:
    """Compress older conversation turns via ILLMClient (sync entry for ConversationManager)."""

    def __init__(self, llm_client: ILLMClient) -> None:
        self._llm = llm_client

    def summarize(
        self,
        messages: list[MessageRecord],
        *,
        existing_summary: str | None = None,
    ) -> str:
        """Blocking summarize; safe when called from run_sync thread pool."""
        return asyncio.run(self._summarize_async(messages, existing_summary=existing_summary))

    async def _summarize_async(
        self,
        messages: list[MessageRecord],
        *,
        existing_summary: str | None = None,
    ) -> str:
        excerpt = build_conversation_excerpt(messages, max_turns=50, max_chars=8000)
        if not excerpt.strip():
            return existing_summary or ""
        user_content = excerpt
        if existing_summary and existing_summary.strip():
            user_content = f"已有摘要：\n{existing_summary.strip()}\n\n新增对话：\n{excerpt}"
        try:
            raw = await self._llm.chat(
                [
                    ChatMessage(role="system", content=SUMMARY_SYSTEM_PROMPT),
                    ChatMessage(role="user", content=user_content),
                ]
            )
            text = raw.strip()
            return text or (existing_summary or excerpt[:500])
        except Exception:
            logger.warning("context summarization LLM failed", exc_info=True)
            if existing_summary:
                return existing_summary
            return excerpt[:500]


def create_context_summarizer(llm_client: ILLMClient) -> IContextSummarizer:
    """Build LLM-backed context summarizer for DI."""
    return LlmContextSummarizer(llm_client)
