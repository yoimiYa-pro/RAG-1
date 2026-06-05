"""LLM-backed query expansion for multi-query and HyDE (IM09)."""

from __future__ import annotations

import logging
import re
from typing import Literal

from app.interfaces import ILLMClient
from app.interfaces.query_rewriter import IQueryRewriter
from app.schemas.types import ChatMessage
from app.services.multi_query_fusion import dedupe_queries

logger = logging.getLogger(__name__)

QueryRewriteMode = Literal["multi_query", "hyde", "both"]

_MULTI_QUERY_SYSTEM = (
    "你是检索查询改写助手。根据用户问题，生成 {count} 条不同表述的中文检索查询。"
    "每条单独一行，不要编号、不要解释、不要空行。"
)
_HYDE_SYSTEM = (
    "根据用户问题，写一段可能出现在知识库中的假设性参考段落（中文，2-4 句），"
    "用于向量检索。只输出段落正文，不要解释。"
)


def _parse_lines(raw: str, *, max_items: int) -> list[str]:
    lines: list[str] = []
    for line in raw.splitlines():
        text = re.sub(r"^\s*[\d]+[.)、]\s*", "", line.strip())
        text = text.strip("-•* \t")
        if text:
            lines.append(text)
        if len(lines) >= max_items:
            break
    return lines


class LlmQueryRewriter:
    """Use ILLMClient to produce multi-query rewrites and/or HyDE passages."""

    def __init__(
        self,
        llm_client: ILLMClient,
        *,
        mode: QueryRewriteMode = "multi_query",
        max_queries: int = 3,
    ) -> None:
        self._llm = llm_client
        self._mode = mode
        self._max_queries = max(1, max_queries)

    async def expand_queries(self, query: str) -> list[str]:
        """Return deduped queries with the original question first."""
        original = query.strip()
        if not original:
            return []

        queries: list[str] = [original]
        try:
            if self._mode in ("multi_query", "both"):
                queries.extend(await self._multi_query(original))
            if self._mode in ("hyde", "both"):
                hyde = await self._hyde_passage(original)
                if hyde:
                    queries.append(hyde)
        except Exception:
            logger.warning("query rewrite failed; using original query only", exc_info=True)
            return [original]

        deduped = dedupe_queries(queries)
        return deduped if deduped else [original]

    async def _multi_query(self, query: str) -> list[str]:
        system = _MULTI_QUERY_SYSTEM.format(count=self._max_queries)
        messages = [
            ChatMessage(role="system", content=system),
            ChatMessage(role="user", content=query),
        ]
        raw = await self._llm.chat(messages)
        return _parse_lines(raw, max_items=self._max_queries)

    async def _hyde_passage(self, query: str) -> str | None:
        messages = [
            ChatMessage(role="system", content=_HYDE_SYSTEM),
            ChatMessage(role="user", content=query),
        ]
        raw = await self._llm.chat(messages)
        text = re.sub(r"\s+", " ", raw.strip())
        return text or None


def create_query_rewriter(
    llm_client: ILLMClient,
    *,
    mode: QueryRewriteMode = "multi_query",
    max_queries: int = 3,
) -> IQueryRewriter:
    """Build an LLM query rewriter."""
    return LlmQueryRewriter(llm_client, mode=mode, max_queries=max_queries)
