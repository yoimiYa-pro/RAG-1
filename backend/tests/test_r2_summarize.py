"""R2 summarization tests (offline fakes)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime

import pytest

from app.orchestrators.summarize import SummarizeOrchestrator, create_summarize_orchestrator
from app.schemas.types import ChatMessage, DocumentMeta, ParsedSegment, QAEvent, ScoredChunk


class _FakeRetrieval:
    def retrieve(
        self,
        query: str,
        top_k: int | None = None,
        *,
        score_threshold: float | None = None,
        filter: dict | None = None,
    ) -> list[ScoredChunk]:
        return [
            ScoredChunk(
                chunk_id="c1",
                document_id="doc-1",
                content="主题相关片段",
                score=0.8,
                filename="b.md",
            ),
        ]


class _FakeLlm:
    async def chat(self, messages: list[ChatMessage]) -> str:
        return "摘要全文"

    async def chat_stream(self, messages: list[ChatMessage]) -> AsyncIterator[str]:
        for part in ["摘", "要"]:
            yield part


class _FakeParser:
    def supports(self, filename: str) -> bool:
        return filename.endswith(".md")

    def parse(self, file_path: str) -> list[ParsedSegment]:
        return [ParsedSegment(text="文档正文", position_meta={"paragraph": 1})]


class _FakeDocumentRepo:
    def __init__(self) -> None:
        now = datetime.now(UTC)
        self._doc = DocumentMeta(
            id="doc-1",
            filename="note.md",
            file_type="md",
            file_path="/data/note.md",
            file_hash="h1",
            status="indexed",
            chunk_count=1,
            created_at=now,
            updated_at=now,
        )

    def create_document(self, meta: DocumentMeta) -> str:
        return meta.id

    def add_chunks(self, document_id: str, chunks: list[object]) -> None:
        pass

    def get_chunk(self, chunk_id: str) -> object:
        return None

    def list_documents(self) -> list[DocumentMeta]:
        return [self._doc]

    def get_document(self, document_id: str) -> DocumentMeta | None:
        if self._doc.id == document_id:
            return self._doc
        return None

    def find_by_hash(self, file_hash: str) -> DocumentMeta | None:
        return None

    def update_document(self, meta: DocumentMeta) -> None:
        self._doc = meta

    def clear_chunks(self, document_id: str) -> None:
        pass

    def delete_document(self, document_id: str) -> None:
        pass


@pytest.fixture
def summarize_orchestrator() -> SummarizeOrchestrator:
    return create_summarize_orchestrator(
        retrieval=_FakeRetrieval(),  # type: ignore[arg-type]
        llm_client=_FakeLlm(),  # type: ignore[arg-type]
        document_repo=_FakeDocumentRepo(),  # type: ignore[arg-type]
        document_parser=_FakeParser(),  # type: ignore[arg-type]
    )


@pytest.mark.asyncio
async def test_summarize_by_topic_stream(summarize_orchestrator: SummarizeOrchestrator) -> None:
    events: list[QAEvent] = []
    async for event in summarize_orchestrator.summarize_stream(topic="产品规划"):
        events.append(event)
    assert [e.event for e in events] == ["token", "token", "done"]
    assert events[-1].content == "摘要"


@pytest.mark.asyncio
async def test_summarize_by_document_stream(summarize_orchestrator: SummarizeOrchestrator) -> None:
    events: list[QAEvent] = []
    async for event in summarize_orchestrator.summarize_stream(document_id="doc-1"):
        events.append(event)
    assert events[-1].content == "摘要"


@pytest.mark.asyncio
async def test_summarize_requires_input(summarize_orchestrator: SummarizeOrchestrator) -> None:
    events: list[QAEvent] = []
    async for event in summarize_orchestrator.summarize_stream():
        events.append(event)
    assert len(events) == 1
    assert events[0].event == "error"
    assert events[0].code == "validation_error"
