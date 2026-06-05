"""RAG question-answer orchestration (M4)."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from typing import Any

from app.exceptions import AppError
from app.interfaces import ICitationAligner, IDocumentRepository, ILLMClient
from app.interfaces.followup_suggestions import IFollowupSuggestionGenerator
from app.interfaces.query_rewriter import IQueryRewriter
from app.interfaces.search_scope import ISearchScopeFilterBuilder
from app.orchestrators._async_utils import run_sync
from app.orchestrators.conversation import ConversationManager
from app.schemas.types import (
    ChatMessage,
    Citation,
    MessageRecord,
    QAEvent,
    QAStageName,
    ScoredChunk,
)
from app.services.citation_alignment import create_citation_aligner
from app.services.retrieval import RetrievalService
from app.services.search_scope import create_search_scope_filter_builder
from app.services.session_title import (
    derive_title_from_messages,
    generate_session_title_from_conversation,
    is_auto_rename_title,
)

logger = logging.getLogger("rag_kb")

NO_EVIDENCE_MESSAGE = "知识库中未找到相关依据，无法回答该问题。"

SYSTEM_PROMPT = (
    '你是基于用户私有知识库的问答助手。仅依据"参考片段"回答；'
    "若片段不足以回答，请明确说明未找到依据，不要编造。回答使用中文。"
)

CITATION_ALIGNMENT_INSTRUCTION = "引用参考片段时，请在相关句末标注来源编号，如 [1][2]。"


def build_system_prompt(*, citation_alignment_enabled: bool = False) -> str:
    """System prompt with optional citation numbering instruction (IM08)."""
    if citation_alignment_enabled:
        return SYSTEM_PROMPT + CITATION_ALIGNMENT_INSTRUCTION
    return SYSTEM_PROMPT


def format_position_label(position_meta: dict[str, Any]) -> str:
    """Human-readable location label for prompts and citations."""
    if not position_meta:
        return ""
    if "page" in position_meta:
        return f"第{position_meta['page']}页"
    if "table_index" in position_meta and "slide" in position_meta:
        slide = position_meta["slide"]
        table_index = position_meta["table_index"]
        row_start = position_meta.get("row_start")
        row_end = position_meta.get("row_end")
        if row_start is not None and row_end is not None:
            return f"幻灯片{slide} 表{table_index} 行{row_start}-{row_end}"
        return f"幻灯片{slide} 表{table_index}"
    if "slide" in position_meta:
        return f"幻灯片{position_meta['slide']}"
    if "sheet" in position_meta:
        sheet = position_meta["sheet"]
        row_start = position_meta.get("row_start")
        row_end = position_meta.get("row_end")
        col_start = position_meta.get("col_start")
        col_end = position_meta.get("col_end")
        if row_start is not None and row_end is not None:
            label = f"{sheet} 行{row_start}-{row_end}"
            if col_start is not None and col_end is not None:
                label += f" 列{col_start}-{col_end}"
            return label
        return str(sheet)
    if "paragraph" in position_meta:
        return f"段落{position_meta['paragraph']}"
    if "char_start" in position_meta and "char_end" in position_meta:
        return f"字符{position_meta['char_start']}-{position_meta['char_end']}"
    return ""


def format_source_label(filename: str, position_meta: dict[str, Any]) -> str:
    """Build source label like '文件A 第3页' for context blocks."""
    position = format_position_label(position_meta)
    if position:
        return f"{filename} {position}"
    return filename


def build_context_block(chunks: list[ScoredChunk]) -> str:
    """Numbered reference chunks for the user prompt."""
    if not chunks:
        return "参考片段：（无检索结果）"
    lines = ["参考片段："]
    for index, chunk in enumerate(chunks, start=1):
        filename = chunk.filename or "未知文件"
        source = format_source_label(filename, chunk.position_meta)
        lines.append(f"  [{index}] (来源: {source}) {chunk.content}")
    return "\n".join(lines)


def build_user_question_block(context_block: str, question: str) -> str:
    """Combine retrieved context with the current question."""
    return f"{context_block}\n\n当前问题：{question}"


def history_to_chat_messages(messages: list[MessageRecord]) -> list[ChatMessage]:
    """Map stored session messages to LLM chat roles."""
    chat: list[ChatMessage] = []
    for msg in messages:
        if msg.role == "user":
            chat.append(ChatMessage(role="user", content=msg.content))
        elif msg.role == "assistant":
            chat.append(ChatMessage(role="assistant", content=msg.content))
    return chat


def build_rag_messages(
    history: list[MessageRecord],
    chunks: list[ScoredChunk],
    question: str,
    *,
    citation_alignment_enabled: bool = False,
) -> list[ChatMessage]:
    """Assemble system + trimmed history + context/question user message."""
    messages: list[ChatMessage] = [
        ChatMessage(
            role="system",
            content=build_system_prompt(
                citation_alignment_enabled=citation_alignment_enabled,
            ),
        )
    ]
    messages.extend(history_to_chat_messages(history))
    context_block = build_context_block(chunks)
    messages.append(
        ChatMessage(
            role="user",
            content=build_user_question_block(context_block, question),
        )
    )
    return messages


def resolve_filename(
    chunk: ScoredChunk,
    document_repo: IDocumentRepository,
) -> str:
    """Resolve display filename from chunk payload or document metadata."""
    if chunk.filename:
        return chunk.filename
    doc = document_repo.get_document(chunk.document_id)
    if doc is not None:
        return doc.filename
    return chunk.document_id


def build_citations(
    chunks: list[ScoredChunk],
    document_repo: IDocumentRepository,
) -> list[Citation]:
    """Map retrieved chunks to citation records (document name + position + snippet)."""
    citations: list[Citation] = []
    for index, chunk in enumerate(chunks, start=1):
        record = document_repo.get_chunk(chunk.chunk_id)
        snippet = record.content if record is not None else chunk.content
        position_meta = record.position_meta if record is not None else chunk.position_meta
        citations.append(
            Citation(
                index=index,
                document_id=chunk.document_id,
                filename=resolve_filename(chunk, document_repo),
                position_meta=position_meta,
                snippet=snippet,
            )
        )
    return citations


def citations_to_json(citations: list[Citation]) -> list[dict[str, Any]]:
    """Serialize citations for message persistence."""
    return [c.model_dump() for c in citations]


def effective_score_threshold(score_threshold: float) -> float | None:
    """Map settings value to retrieval filter; 0 or negative means no filter."""
    return score_threshold if score_threshold > 0 else None


class RagQaOrchestrator:
    """Orchestrate retrieval, prompting, streaming LLM, citations, and history."""

    def __init__(
        self,
        conversation: ConversationManager,
        retrieval: RetrievalService,
        llm_client: ILLMClient,
        document_repo: IDocumentRepository,
        *,
        top_k: int | None = None,
        score_threshold: float = 0.0,
        citation_alignment_enabled: bool = False,
        citation_aligner: ICitationAligner | None = None,
        query_rewrite_enabled: bool = False,
        query_rewriter: IQueryRewriter | None = None,
        scoped_qa_enabled: bool = False,
        multi_kb_enabled: bool = False,
        scope_filter_builder: ISearchScopeFilterBuilder | None = None,
        sse_stage_events_enabled: bool = False,
        followup_suggestions_enabled: bool = False,
        followup_generator: IFollowupSuggestionGenerator | None = None,
    ) -> None:
        self._conversation = conversation
        self._retrieval = retrieval
        self._llm = llm_client
        self._document_repo = document_repo
        self._top_k = top_k
        self._score_threshold = score_threshold
        self._citation_alignment_enabled = citation_alignment_enabled
        self._citation_aligner = citation_aligner or create_citation_aligner()
        self._query_rewrite_enabled = query_rewrite_enabled
        self._query_rewriter = query_rewriter
        self._scoped_qa_enabled = scoped_qa_enabled
        self._multi_kb_enabled = multi_kb_enabled
        self._scope_filter_builder = scope_filter_builder or create_search_scope_filter_builder()
        self._sse_stage_events_enabled = sse_stage_events_enabled
        self._followup_suggestions_enabled = followup_suggestions_enabled
        self._followup_generator = followup_generator

    async def _maybe_followup_suggestions(
        self,
        *,
        question: str,
        answer_text: str,
        chunks: list[ScoredChunk],
    ) -> list[str] | None:
        if not self._followup_suggestions_enabled or self._followup_generator is None:
            return None
        try:
            suggestions = await self._followup_generator.generate(
                question=question,
                answer=answer_text,
                chunks=chunks,
            )
        except Exception:
            logger.warning(
                "follow-up suggestions failed session question_len=%s",
                len(question),
                exc_info=True,
            )
            return None
        if not suggestions:
            return None
        return suggestions

    def _yield_stage(self, stage: QAStageName) -> QAEvent | None:
        if not self._sse_stage_events_enabled:
            return None
        return QAEvent(event="stage", stage=stage)

    def _resolve_retrieval_filter(
        self,
        document_ids: list[str] | None,
        tags: list[str] | None,
        kb_ids: list[str] | None,
    ) -> dict[str, Any] | None:
        if not self._scoped_qa_enabled and not self._multi_kb_enabled:
            return None
        scope_docs = document_ids if self._scoped_qa_enabled else None
        scope_tags = tags if self._scoped_qa_enabled else None
        scope_kbs = kb_ids if self._multi_kb_enabled else None
        return self._scope_filter_builder.build_filter(scope_docs, scope_tags, scope_kbs)

    async def _maybe_rename_session(self, session_id: str) -> str | None:
        session = await run_sync(self._conversation.get_session, session_id)
        if session is None or session.archived:
            return None
        if not is_auto_rename_title(session.title, title_manual=session.title_manual):
            return None
        messages = await run_sync(self._conversation.get_history, session_id)
        if not messages:
            return None
        try:
            title = await generate_session_title_from_conversation(self._llm, messages)
        except Exception:
            logger.warning(
                "session title generation failed session_id=%s",
                session_id,
                exc_info=True,
            )
            title = derive_title_from_messages(messages)
        await run_sync(
            self._conversation.update_session_title,
            session_id,
            title,
            manual=False,
        )
        return title

    async def answer_stream(
        self,
        session_id: str,
        question: str,
        *,
        document_ids: list[str] | None = None,
        tags: list[str] | None = None,
        kb_ids: list[str] | None = None,
    ) -> AsyncIterator[QAEvent]:
        """Stream tokens, then citations and done; persist messages on success."""
        question = question.strip()
        if not question:
            yield QAEvent(
                event="error",
                code="validation_error",
                message="问题不能为空",
            )
            return

        try:
            session = await run_sync(self._conversation.get_session, session_id)
            if session is not None and session.archived:
                yield QAEvent(
                    event="error",
                    code="validation_error",
                    message="已归档会话不可继续对话",
                )
                return

            history = await run_sync(self._conversation.get_trimmed_context, session_id)
            stage_event = self._yield_stage("retrieving")
            if stage_event is not None:
                yield stage_event
            threshold = effective_score_threshold(self._score_threshold)
            retrieval_filter = self._resolve_retrieval_filter(
                document_ids,
                tags,
                kb_ids,
            )
            if self._query_rewrite_enabled and self._query_rewriter is not None:
                queries = await self._query_rewriter.expand_queries(question)
                chunks = await run_sync(
                    self._retrieval.retrieve_fused,
                    queries,
                    top_k=self._top_k,
                    rerank_query=question,
                    score_threshold=threshold,
                    filter=retrieval_filter,
                )
            else:
                chunks = await run_sync(
                    self._retrieval.retrieve,
                    question,
                    top_k=self._top_k,
                    score_threshold=threshold,
                    filter=retrieval_filter,
                )
            if not chunks:
                await run_sync(self._conversation.append_message, session_id, "user", question)
                assistant_id = await run_sync(
                    self._conversation.append_message,
                    session_id,
                    "assistant",
                    NO_EVIDENCE_MESSAGE,
                    citations=[],
                )
                new_title = await self._maybe_rename_session(session_id)
                yield QAEvent(event="token", delta=NO_EVIDENCE_MESSAGE)
                yield QAEvent(event="citations", citations=[])
                yield QAEvent(
                    event="done",
                    message_id=assistant_id,
                    session_title=new_title,
                )
                logger.info(
                    "answer_stream no evidence session_id=%s score_threshold=%s",
                    session_id,
                    self._score_threshold,
                )
                return

            messages = build_rag_messages(
                history,
                chunks,
                question,
                citation_alignment_enabled=self._citation_alignment_enabled,
            )

            stage_event = self._yield_stage("generating")
            if stage_event is not None:
                yield stage_event

            answer_parts: list[str] = []
            async for token in self._llm.chat_stream(messages):
                answer_parts.append(token)
                yield QAEvent(event="token", delta=token)

            answer_text = "".join(answer_parts)
            citations = await run_sync(build_citations, chunks, self._document_repo)
            cited_indices: list[int] | None = None
            sse_citations = citations
            if self._citation_alignment_enabled:
                cited_indices = self._citation_aligner.extract_cited_indices(
                    answer_text,
                    len(citations),
                )
                citations = self._citation_aligner.mark_citations(citations, cited_indices)
                sse_citations = self._citation_aligner.sse_citations(
                    citations,
                    cited_indices,
                )
            citation_payload = citations_to_json(citations)

            await run_sync(self._conversation.append_message, session_id, "user", question)
            assistant_id = await run_sync(
                self._conversation.append_message,
                session_id,
                "assistant",
                answer_text,
                citations=citation_payload,
            )

            new_title = await self._maybe_rename_session(session_id)
            followup = await self._maybe_followup_suggestions(
                question=question,
                answer_text=answer_text,
                chunks=chunks,
            )

            yield QAEvent(
                event="citations",
                citations=sse_citations,
                cited_indices=cited_indices,
            )
            yield QAEvent(
                event="done",
                message_id=assistant_id,
                session_title=new_title,
                followup_suggestions=followup,
            )
            logger.info(
                "answer_stream completed session_id=%s citation_count=%s",
                session_id,
                len(citations),
            )
        except AppError as exc:
            logger.warning(
                "answer_stream app error session_id=%s code=%s",
                session_id,
                exc.code,
            )
            yield QAEvent(
                event="error",
                code=exc.code,
                message=exc.message,
            )
        except Exception:
            logger.exception("answer_stream failed session_id=%s", session_id)
            yield QAEvent(
                event="error",
                code="external_service_error",
                message="问答失败，请稍后重试",
            )


def create_rag_qa_orchestrator(
    conversation: ConversationManager,
    retrieval: RetrievalService,
    llm_client: ILLMClient,
    document_repo: IDocumentRepository,
    *,
    top_k: int | None = None,
    score_threshold: float = 0.0,
    citation_alignment_enabled: bool = False,
    citation_aligner: ICitationAligner | None = None,
    query_rewrite_enabled: bool = False,
    query_rewriter: IQueryRewriter | None = None,
    scoped_qa_enabled: bool = False,
    multi_kb_enabled: bool = False,
    scope_filter_builder: ISearchScopeFilterBuilder | None = None,
    sse_stage_events_enabled: bool = False,
    followup_suggestions_enabled: bool = False,
    followup_generator: IFollowupSuggestionGenerator | None = None,
) -> RagQaOrchestrator:
    """Build RAG QA orchestrator with injectable dependencies."""
    return RagQaOrchestrator(
        conversation=conversation,
        retrieval=retrieval,
        llm_client=llm_client,
        document_repo=document_repo,
        top_k=top_k,
        score_threshold=score_threshold,
        citation_alignment_enabled=citation_alignment_enabled,
        citation_aligner=citation_aligner,
        query_rewrite_enabled=query_rewrite_enabled,
        query_rewriter=query_rewriter,
        scoped_qa_enabled=scoped_qa_enabled,
        multi_kb_enabled=multi_kb_enabled,
        scope_filter_builder=scope_filter_builder,
        sse_stage_events_enabled=sse_stage_events_enabled,
        followup_suggestions_enabled=followup_suggestions_enabled,
        followup_generator=followup_generator,
    )
