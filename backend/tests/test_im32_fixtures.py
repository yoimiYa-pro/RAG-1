"""IM32 shared test fixtures (qdrant_memory, qdrant_service, fake_llm)."""

from __future__ import annotations

from app.interfaces import ILLMClient
from app.schemas.types import VectorPoint
from app.services.vector_qdrant import QdrantVectorStore
from tests.fakes import FakeLLM


def test_qdrant_memory_fixture_round_trip(qdrant_memory: QdrantVectorStore) -> None:
    vector = [0.0] * 1024
    vector[0] = 1.0
    qdrant_memory.upsert(
        [
            VectorPoint(
                id="fx-chunk",
                vector=vector,
                payload={"document_id": "fx-doc", "content": "fixture smoke"},
            ),
        ]
    )
    hits = qdrant_memory.search(vector, top_k=1)
    assert hits and hits[0].chunk_id == "fx-chunk"


def test_fake_llm_fixture_is_illm_client(fake_llm: FakeLLM) -> None:
    assert isinstance(fake_llm, ILLMClient)
