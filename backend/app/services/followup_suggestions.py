"""LLM-backed follow-up question suggestions after RAG answers (IM29)."""

from __future__ import annotations

import logging
import re

from app.interfaces import ILLMClient
from app.interfaces.followup_suggestions import IFollowupSuggestionGenerator
from app.orchestrators.rag_qa import build_context_block
from app.schemas.types import ChatMessage, ScoredChunk

logger = logging.getLogger(__name__)

_FOLLOWUP_SYSTEM = (
    "你是追问建议助手。根据用户问题、助手回答与参考片段，生成恰好 3 条用户可能继续追问的中文问题。"
    "每条单独一行，不要编号、不要解释、不要空行。"
)
_SUGGESTION_COUNT = 3


def _parse_suggestion_lines(raw: str, *, max_items: int) -> list[str]:
    lines: list[str] = []
    for line in raw.splitlines():
        text = re.sub(r"^\s*[\d]+[.)、]\s*", "", line.strip())
        text = text.strip("-•* \t")
        if text:
            lines.append(text)
        if len(lines) >= max_items:
            break
    return lines


class LlmFollowupSuggestionGenerator:
    """Use ILLMClient to propose follow-up questions grounded in retrieval."""

    def __init__(self, llm_client: ILLMClient) -> None:
        self._llm = llm_client

    async def generate(
        self,
        *,
        question: str,
        answer: str,
        chunks: list[ScoredChunk],
    ) -> list[str]:
        q = question.strip()
        a = answer.strip()
        if not q or not a:
            return []
        context_block = build_context_block(chunks)
        user_content = (
            f"{context_block}\n\n"
            f"用户问题：{q}\n\n"
            f"助手回答：{a}\n\n"
            "请生成 3 条延伸追问。"
        )
        messages = [
            ChatMessage(role="system", content=_FOLLOWUP_SYSTEM),
            ChatMessage(role="user", content=user_content),
        ]
        try:
            raw = await self._llm.chat(messages)
        except Exception:
            logger.warning("follow-up suggestion generation failed", exc_info=True)
            return []
        lines = _parse_suggestion_lines(raw, max_items=_SUGGESTION_COUNT)
        return lines[:_SUGGESTION_COUNT]


def create_followup_suggestion_generator(
    llm_client: ILLMClient,
) -> IFollowupSuggestionGenerator:
    """Build an LLM follow-up suggestion generator."""
    return LlmFollowupSuggestionGenerator(llm_client)
