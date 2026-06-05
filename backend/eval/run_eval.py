#!/usr/bin/env python
"""Offline evaluation CLI (IM31).

Usage (from repo root, with .venv):
  .venv\\Scripts\\python.exe backend/eval/run_eval.py --mock
  .venv\\Scripts\\python.exe backend/eval/run_eval.py --mock --compare-rerank
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

_BACKEND = Path(__file__).resolve().parents[1]
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from app.config import Settings, get_settings  # noqa: E402
from app.dependencies import create_dependencies, reset_container  # noqa: E402
from app.eval.dataset import EvalSample, load_dataset  # noqa: E402
from app.interfaces.eval_harness import EvalReport  # noqa: E402
from app.schemas.types import ScoredChunk  # noqa: E402
from app.services.eval_harness import (  # noqa: E402
    OfflineEvalHarness,
    config_snapshot_from_settings,
)
from app.services.retrieval import RetrievalService  # noqa: E402


def _default_dataset_path() -> Path:
    return Path(__file__).resolve().parent / "dataset.jsonl"


class _KeywordRankEmbedder:
    """Fake embedder; ranking delegated to vector store keyword logic."""

    @property
    def dim(self) -> int:
        return 4

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0, 0.0, 0.0] for _ in texts]

    def embed_query(self, text: str) -> list[float]:
        return [1.0, 0.0, 0.0, 0.0]


class _KeywordRankStore:
    """In-memory store ranking chunks by keyword overlap with the query."""

    def __init__(self, chunks: list[ScoredChunk]) -> None:
        self._chunks = chunks
        self._last_query: str = ""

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
        query = self._last_query.lower()
        scored: list[tuple[float, ScoredChunk]] = []
        for chunk in self._chunks:
            content = chunk.content.lower()
            hits = sum(1 for word in query.split() if word in content)
            scored.append((float(hits), chunk))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [c.model_copy(update={"score": s}) for s, c in scored[:top_k]]

    def delete_by_document(self, document_id: str) -> None:
        del document_id

    def set_query(self, query: str) -> None:
        self._last_query = query


class _QueryCapturingRetrieval(RetrievalService):
    """Wrap retrieval to pass query text into the mock store."""

    def __init__(
        self,
        embedder: _KeywordRankEmbedder,
        store: _KeywordRankStore,
        *,
        default_top_k: int = 5,
        candidate_k: int = 20,
        reranker: object | None = None,
        hybrid_search_enabled: bool = False,
    ) -> None:
        super().__init__(
            embedder,
            store,
            default_top_k=default_top_k,
            candidate_k=candidate_k,
            reranker=reranker,  # type: ignore[arg-type]
            hybrid_search_enabled=hybrid_search_enabled,
        )
        self._mock_store = store

    def retrieve(
        self,
        query: str,
        top_k: int | None = None,
        *,
        score_threshold: float | None = None,
        filter: dict[str, Any] | None = None,
    ) -> list[ScoredChunk]:
        self._mock_store.set_query(query)
        return super().retrieve(
            query,
            top_k,
            score_threshold=score_threshold,
            filter=filter,
        )


class _OrderReranker:
    def __init__(self, order: list[str]) -> None:
        self._order = order

    def rerank(self, query: str, chunks: list[ScoredChunk]) -> list[ScoredChunk]:
        del query
        by_doc = {c.document_id: c for c in chunks}
        ranked: list[ScoredChunk] = []
        for i, doc_id in enumerate(self._order):
            if doc_id in by_doc:
                chunk = by_doc[doc_id].model_copy(
                    update={"rerank_score": float(len(self._order) - i)},
                )
                ranked.append(chunk)
        for c in chunks:
            if c.document_id not in self._order:
                ranked.append(c.model_copy(update={"rerank_score": 0.0}))
        return ranked


def _chunks_from_samples(samples: list[EvalSample]) -> list[ScoredChunk]:
    chunks: list[ScoredChunk] = []
    for sample in samples:
        for doc_id in sample.expected_doc_ids:
            keywords = " ".join(sample.expected_keywords) if sample.expected_keywords else doc_id
            content = f"{sample.question} {keywords}"
            chunks.append(
                ScoredChunk(
                    chunk_id=f"chunk-{doc_id}",
                    document_id=doc_id,
                    content=content,
                    score=0.5,
                )
            )
        for doc_id in ("doc-noise-a", "doc-noise-b"):
            if doc_id not in sample.expected_doc_ids:
                chunks.append(
                    ScoredChunk(
                        chunk_id=f"chunk-{doc_id}-{hash(sample.question) % 1000}",
                        document_id=doc_id,
                        content="无关噪声内容",
                        score=0.1,
                    )
                )
    return chunks


def _build_mock_retrieval(
    samples: list[EvalSample],
    *,
    reranker: object | None = None,
    settings: Settings | None = None,
) -> RetrievalService:
    cfg = settings or get_settings()
    store = _KeywordRankStore(_chunks_from_samples(samples))
    embedder = _KeywordRankEmbedder()
    return _QueryCapturingRetrieval(
        embedder,
        store,
        default_top_k=cfg.top_k,
        candidate_k=cfg.retrieve_candidate_k,
        reranker=reranker,  # type: ignore[arg-type]
        hybrid_search_enabled=cfg.hybrid_search_enabled,
    )


def _report_to_table(report: EvalReport) -> str:
    lines = [
        f"Samples: {report.sample_count}",
        f"Config: rerank={report.config.rerank_enabled} threshold={report.config.score_threshold}",
    ]
    for key, value in sorted(report.aggregate.items()):
        lines.append(f"  {key}: {value:.4f}")
    lines.append("")
    lines.append(f"{'Question':<40} {'MRR':>6} {'R@1':>6} {'R@5':>6}")
    for sample in report.samples:
        q = sample.question[:37] + "..." if len(sample.question) > 40 else sample.question
        r1 = sample.recall_at_k.get("1", 0.0)
        r5 = sample.recall_at_k.get("5", 0.0)
        lines.append(f"{q:<40} {sample.mrr:6.3f} {r1:6.3f} {r5:6.3f}")
    return "\n".join(lines)


def _run_with_dependencies(dataset_path: Path) -> EvalReport:
    reset_container()
    deps = create_dependencies()
    if deps.retrieval is None:
        msg = "retrieval service not configured"
        raise RuntimeError(msg)
    settings = get_settings()
    harness = OfflineEvalHarness(
        deps.retrieval,
        top_k=settings.top_k,
        score_threshold=settings.score_threshold,
        config_snapshot=config_snapshot_from_settings(settings),
    )
    return harness.run_from_file(dataset_path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run offline RAG retrieval evaluation (IM31)")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=_default_dataset_path(),
        help="Path to JSONL evaluation dataset",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Use in-memory fake embedder/store (no external services)",
    )
    parser.add_argument(
        "--compare-rerank",
        action="store_true",
        help="With --mock: run twice with rerank off/on and print both reports",
    )
    parser.add_argument(
        "--format",
        choices=("table", "json"),
        default="table",
        help="Output format",
    )
    args = parser.parse_args(argv)

    if not args.dataset.is_file():
        print(f"Dataset not found: {args.dataset}", file=sys.stderr)
        return 1

    samples = load_dataset(args.dataset)

    if args.mock:
        if args.compare_rerank:
            doc_order = [s.expected_doc_ids[0] for s in samples if s.expected_doc_ids]
            doc_order = list(dict.fromkeys(reversed(doc_order)))
            off = OfflineEvalHarness(
                _build_mock_retrieval(samples, reranker=None),
                config_snapshot=config_snapshot_from_settings(get_settings()).model_copy(
                    update={"rerank_enabled": False}
                ),
            ).run(samples)
            on = OfflineEvalHarness(
                _build_mock_retrieval(samples, reranker=_OrderReranker(doc_order)),
                config_snapshot=config_snapshot_from_settings(get_settings()).model_copy(
                    update={"rerank_enabled": True}
                ),
            ).run(samples)
            reports = [("rerank_off", off), ("rerank_on", on)]
        else:
            report = OfflineEvalHarness(_build_mock_retrieval(samples)).run(samples)
            reports = [("mock", report)]
    else:
        report = _run_with_dependencies(args.dataset)
        reports = [("live", report)]

    for label, report in reports:
        if len(reports) > 1:
            print(f"=== {label} ===")
        if args.format == "json":
            print(json.dumps(report.model_dump(), ensure_ascii=False, indent=2))
        else:
            print(_report_to_table(report))
            print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
