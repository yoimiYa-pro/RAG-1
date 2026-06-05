"""IM31 offline evaluation harness tests (offline fakes)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import reset_settings
from app.dependencies import create_dependencies, reset_container
from app.eval.dataset import EvalSample, load_dataset
from app.eval.metrics import citation_coverage, mrr, recall_at_k
from app.interfaces.eval_harness import EvalConfigSnapshot
from app.main import app
from app.schemas.types import ScoredChunk
from app.services.eval_harness import OfflineEvalHarness, config_snapshot_from_settings
from app.services.retrieval import RetrievalService

FIXED_QUERY_VECTOR = [1.0, 0.0, 0.0, 0.0]


class _FakeEmbedder:
    @property
    def dim(self) -> int:
        return 4

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0, 0.0, 0.0] for _ in texts]

    def embed_query(self, text: str) -> list[float]:
        del text
        return list(FIXED_QUERY_VECTOR)


class _FixedOrderStore:
    def __init__(self, chunks: list[ScoredChunk]) -> None:
        self._chunks = chunks
        self.last_top_k: int | None = None

    def upsert(self, points: object) -> None:
        del points

    def search(
        self,
        query_vector: list[float],
        top_k: int,
        filter: dict[str, Any] | None = None,
        *,
        sparse_vector: dict[int, float] | None = None,
    ) -> list[ScoredChunk]:
        del query_vector, filter, sparse_vector
        self.last_top_k = top_k
        return self._chunks[:top_k]

    def delete_by_document(self, document_id: str) -> None:
        del document_id


class _OrderReranker:
    def __init__(self, order: list[str]) -> None:
        self._order = order

    def rerank(self, query: str, chunks: list[ScoredChunk]) -> list[ScoredChunk]:
        del query
        by_doc = {c.document_id: c for c in chunks}
        return [
            by_doc[doc_id].model_copy(update={"rerank_score": float(len(self._order) - i)})
            for i, doc_id in enumerate(self._order)
            if doc_id in by_doc
        ]


def _chunk(doc_id: str, score: float = 0.9) -> ScoredChunk:
    return ScoredChunk(
        chunk_id=f"c-{doc_id}",
        document_id=doc_id,
        content=f"content-{doc_id}",
        score=score,
    )


@pytest.mark.parametrize(
    ("retrieved", "expected", "k", "want"),
    [
        (["a", "b", "c"], {"a"}, 1, 1.0),
        (["x", "a", "b"], {"a", "b"}, 2, 0.5),
        (["x", "y"], {"a"}, 5, 0.0),
        ([], {"a"}, 3, 0.0),
        (["a"], set(), 1, 1.0),
    ],
)
def test_recall_at_k(retrieved: list[str], expected: set[str], k: int, want: float) -> None:
    assert recall_at_k(retrieved, expected, k) == want


@pytest.mark.parametrize(
    ("retrieved", "expected", "want"),
    [
        (["x", "target", "y"], {"target"}, 0.5),
        (["target", "other"], {"target"}, 1.0),
        (["x", "y"], {"target"}, 0.0),
        ([], {"target"}, 0.0),
        (["a"], set(), 1.0),
    ],
)
def test_mrr(retrieved: list[str], expected: set[str], want: float) -> None:
    assert mrr(retrieved, expected) == want


@pytest.mark.parametrize(
    ("cited", "total", "want"),
    [
        ([1, 2], 4, 0.5),
        ([1, 1, 2], 3, 2 / 3),
        ([], 3, 0.0),
        ([1], 0, 0.0),
    ],
)
def test_citation_coverage(cited: list[int], total: int, want: float) -> None:
    assert citation_coverage(cited, total) == want


def test_load_dataset(tmp_path: Path) -> None:
    path = tmp_path / "data.jsonl"
    path.write_text(
        '{"question": "q1", "expected_doc_ids": ["d1"]}\n# comment\n\n',
        encoding="utf-8",
    )
    samples = load_dataset(path)
    assert len(samples) == 1
    assert samples[0].question == "q1"


def test_load_dataset_invalid_line(tmp_path: Path) -> None:
    path = tmp_path / "bad.jsonl"
    path.write_text("{not json}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid dataset line"):
        load_dataset(path)


def test_harness_run_with_fake_retrieval() -> None:
    chunks = [_chunk("doc-a", 0.9), _chunk("doc-b", 0.8), _chunk("doc-c", 0.7)]
    retrieval = RetrievalService(_FakeEmbedder(), _FixedOrderStore(chunks), default_top_k=3)
    harness = OfflineEvalHarness(
        retrieval,
        config_snapshot=EvalConfigSnapshot(
            top_k=3,
            rerank_enabled=False,
            hybrid_search_enabled=False,
            score_threshold=0.0,
            retrieve_candidate_k=3,
            chunk_size=512,
            chunk_overlap=64,
        ),
    )
    samples = [
        EvalSample(question="q", expected_doc_ids=["doc-a"]),
        EvalSample(question="q2", expected_doc_ids=["doc-z"]),
    ]
    report = harness.run(samples, cited_indices_per_sample=[[1], [1, 2]])
    assert report.sample_count == 2
    assert report.samples[0].mrr == 1.0
    assert report.samples[0].recall_at_k["1"] == 1.0
    assert report.samples[1].mrr == 0.0
    assert report.aggregate["mrr"] == 0.5
    assert report.samples[0].citation_coverage == 1 / 3


def test_harness_compare_rerank_changes_mrr() -> None:
    chunks = [_chunk("doc-a"), _chunk("doc-b"), _chunk("doc-c")]
    store = _FixedOrderStore(chunks)
    sample = EvalSample(question="q", expected_doc_ids=["doc-c"])
    off = OfflineEvalHarness(
        RetrievalService(_FakeEmbedder(), store, default_top_k=3),
    ).run([sample])
    on = OfflineEvalHarness(
        RetrievalService(
            _FakeEmbedder(),
            store,
            default_top_k=3,
            candidate_k=3,
            reranker=_OrderReranker(["doc-c", "doc-b", "doc-a"]),
        ),
    ).run([sample])
    assert off.samples[0].mrr == pytest.approx(1 / 3)
    assert on.samples[0].mrr == 1.0


def test_config_snapshot_from_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    reset_settings()
    monkeypatch.setenv("RERANK_ENABLED", "true")
    monkeypatch.setenv("SCORE_THRESHOLD", "0.5")
    monkeypatch.setenv("CHUNK_SIZE", "256")
    reset_settings()
    snap = config_snapshot_from_settings()
    assert snap.rerank_enabled is True
    assert snap.score_threshold == 0.5
    assert snap.chunk_size == 256
    reset_settings()


def test_di_eval_harness_none_by_default() -> None:
    reset_container()
    reset_settings()
    deps = create_dependencies()
    assert deps.eval_harness is None


def test_di_wires_eval_harness_when_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    reset_container()
    reset_settings()
    monkeypatch.setenv("BGE_USE_MOCK", "true")
    monkeypatch.setenv("EVAL_ENABLED", "true")
    reset_settings()
    deps = create_dependencies()
    assert deps.eval_harness is not None
    assert isinstance(deps.eval_harness, OfflineEvalHarness)
    reset_container()
    reset_settings()


@pytest.mark.asyncio
async def test_eval_api_disabled_by_default(client: AsyncClient) -> None:
    resp = await client.post("/api/eval/run")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_eval_api_runs_when_enabled(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    dataset = tmp_path / "mini.jsonl"
    dataset.write_text(
        '{"question": "什么是 RAG？", "expected_doc_ids": ["doc-rag"]}\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("EVAL_ENABLED", "true")
    monkeypatch.setenv("EVAL_DATASET_PATH", str(dataset))
    reset_settings()
    reset_container()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        resp = await ac.post("/api/eval/run")
    assert resp.status_code == 200
    body = resp.json()
    assert body["sample_count"] == 1
    assert "aggregate" in body


def test_repo_dataset_loads() -> None:
    path = Path(__file__).resolve().parents[1] / "eval" / "dataset.jsonl"
    samples = load_dataset(path)
    assert 10 <= len(samples) <= 30
    assert all(s.question for s in samples)


def test_run_eval_cli_mock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import importlib.util

    dataset = tmp_path / "cli.jsonl"
    dataset.write_text(
        json.dumps(
            {
                "question": "RAG 是什么",
                "expected_doc_ids": ["doc-rag"],
                "expected_keywords": ["RAG"],
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    run_eval_path = Path(__file__).resolve().parents[1] / "eval" / "run_eval.py"
    spec = importlib.util.spec_from_file_location("run_eval", run_eval_path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.chdir(Path(__file__).resolve().parents[1])
    assert module.main(["--mock", "--dataset", str(dataset), "--format", "json"]) == 0
