"""R3 writing assistant tests (offline fakes)."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from httpx import AsyncClient

from app.api.deps import get_writing
from app.main import app
from app.orchestrators.writing import WritingOrchestrator, create_writing_orchestrator
from app.schemas.types import ChatMessage, QAEvent, ScoredChunk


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
                content="参考资料",
                score=0.7,
                filename="ref.txt",
            ),
        ]


class _FakeLlm:
    async def chat(self, messages: list[ChatMessage]) -> str:
        return "草稿"

    async def chat_stream(self, messages: list[ChatMessage]) -> AsyncIterator[str]:
        yield "草"
        yield "稿"


@pytest.fixture
def writing_orchestrator() -> WritingOrchestrator:
    return create_writing_orchestrator(
        retrieval=_FakeRetrieval(),  # type: ignore[arg-type]
        llm_client=_FakeLlm(),  # type: ignore[arg-type]
    )


@pytest.mark.asyncio
async def test_write_stream(writing_orchestrator: WritingOrchestrator) -> None:
    events: list[QAEvent] = []
    async for event in writing_orchestrator.write_stream("报告", requirements="简洁"):
        events.append(event)
    assert [e.event for e in events] == ["token", "token", "done"]
    assert events[-1].content == "草稿"


@pytest.mark.asyncio
async def test_write_empty_topic_yields_error(writing_orchestrator: WritingOrchestrator) -> None:
    events: list[QAEvent] = []
    async for event in writing_orchestrator.write_stream("  "):
        events.append(event)
    assert events[0].event == "error"


@pytest.mark.asyncio
async def test_post_write_sse(client: AsyncClient) -> None:
    orch = create_writing_orchestrator(
        retrieval=_FakeRetrieval(),  # type: ignore[arg-type]
        llm_client=_FakeLlm(),  # type: ignore[arg-type]
    )
    app.dependency_overrides[get_writing] = lambda: orch
    try:
        resp = await client.post(
            "/api/write",
            json={"topic": "方案", "requirements": "分点"},
        )
        assert resp.status_code == 200
        body = resp.text
        assert "event: token" in body
        assert "event: done" in body
    finally:
        app.dependency_overrides.pop(get_writing, None)
