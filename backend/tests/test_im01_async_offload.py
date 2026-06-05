"""IM01: thread-pool offload — behavior parity and event-loop concurrency."""

from __future__ import annotations

import asyncio
import time
from typing import Any

import pytest

from app.orchestrators._async_utils import run_sync
from app.orchestrators.conversation import create_conversation_manager
from app.orchestrators.ingestion import IngestionOrchestrator
from app.orchestrators.rag_qa import create_rag_qa_orchestrator
from app.schemas.types import IngestFile, ParsedSegment, QAEvent, ScoredChunk, VectorPoint
from app.services.retrieval import RetrievalService
from tests.fakes import FakeLLM
from tests.test_m3_ingestion import (
    _FakeEmbedder,
    _FakeFileStore,
    _FakeParser,
    _FakeVectorStore,
    _MemoryDocumentRepository,
)
from tests.test_m4_rag_qa import (
    _MemoryDocumentRepository as _RagDocRepo,
)
from tests.test_m4_rag_qa import (
    _MemorySessionRepository,
    _scored_chunk,
)


class _SlowFakeEmbedder(_FakeEmbedder):
    """Simulate blocking embed work for concurrency tests."""

    def __init__(self, delay: float = 0.12) -> None:
        super().__init__()
        self.delay = delay

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        time.sleep(self.delay)
        return super().embed_documents(texts)


class _SlowFakeRetrievalEmbedder:
    def __init__(self, delay: float = 0.12) -> None:
        self.delay = delay
        self.last_query: str | None = None

    @property
    def dim(self) -> int:
        return 4

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0, 0.0, 0.0] for _ in texts]

    def embed_query(self, text: str) -> list[float]:
        time.sleep(self.delay)
        self.last_query = text
        return [1.0, 0.0, 0.0, 0.0]


class _FakeVectorStoreForRag:
    def upsert(self, points: list[VectorPoint]) -> None:
        pass

    def search(
        self,
        query_vector: list[float],
        top_k: int,
        filter: dict[str, Any] | None = None,
        *,
        sparse_vector: dict[int, float] | None = None,
    ) -> list[ScoredChunk]:
        return [_scored_chunk("chunk-1")][:top_k]

    def delete_by_document(self, document_id: str) -> None:
        pass


@pytest.mark.asyncio
async def test_run_sync_offloads_blocking_work() -> None:
    started = time.monotonic()

    def blocking_add(a: int, b: int) -> int:
        time.sleep(0.08)
        return a + b

    result = await run_sync(blocking_add, 2, 3)
    elapsed = time.monotonic() - started
    assert result == 5
    assert elapsed >= 0.07


@pytest.mark.asyncio
async def test_ingest_concurrent_requests_do_not_block_event_loop() -> None:
    delay = 0.12
    parser = _FakeParser(
        segments=[ParsedSegment(text="短文本。", position_meta={"page": 1})],
    )
    orchestrator = IngestionOrchestrator(
        document_parser=parser,
        embedder=_SlowFakeEmbedder(delay=delay),
        vector_store=_FakeVectorStore(),
        document_repo=_MemoryDocumentRepository(),
        file_store=_FakeFileStore(),
        chunk_size=512,
        chunk_overlap=64,
    )

    started = time.monotonic()
    results = await asyncio.gather(
        orchestrator.ingest(IngestFile(content=b"a1", filename="one.txt")),
        orchestrator.ingest(IngestFile(content=b"b2", filename="two.txt")),
    )
    elapsed = time.monotonic() - started

    assert len(results) == 2
    assert all(r.status == "indexed" for r in results)
    serial_lower_bound = 2 * delay
    assert elapsed < serial_lower_bound * 0.85


@pytest.mark.asyncio
async def test_answer_stream_concurrent_retrieval_non_blocking() -> None:
    delay = 0.12
    session_repo = _MemorySessionRepository()
    conversation = create_conversation_manager(session_repo)
    document_repo = _RagDocRepo()
    retrieval = RetrievalService(
        _SlowFakeRetrievalEmbedder(delay=delay),
        _FakeVectorStoreForRag(),
        default_top_k=1,
    )
    orchestrator = create_rag_qa_orchestrator(
        conversation=conversation,
        retrieval=retrieval,
        llm_client=FakeLLM(tokens=["x"]),
        document_repo=document_repo,
        top_k=1,
    )
    session_a = conversation.create_session("a")
    session_b = conversation.create_session("b")

    async def collect(session_id: str) -> list[QAEvent]:
        return [e async for e in orchestrator.answer_stream(session_id, "问题")]

    started = time.monotonic()
    events_a, events_b = await asyncio.gather(
        collect(session_a),
        collect(session_b),
    )
    elapsed = time.monotonic() - started

    assert events_a[-1].event == "done"
    assert events_b[-1].event == "done"
    assert elapsed < 2 * delay * 0.85
