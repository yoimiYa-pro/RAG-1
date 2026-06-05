"""Offline evaluation harness (IM31)."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from app.config import Settings, get_settings
from app.eval.dataset import EvalSample, load_dataset
from app.eval.metrics import citation_coverage, mrr, recall_at_k
from app.interfaces.eval_harness import EvalConfigSnapshot, EvalReport, EvalSampleResult
from app.services.retrieval import RetrievalService

_DEFAULT_K_VALUES: tuple[int, ...] = (1, 3, 5)


class OfflineEvalHarness:
    """Evaluate ``RetrievalService`` against labeled questions (offline)."""

    def __init__(
        self,
        retrieval: RetrievalService,
        *,
        top_k: int = 5,
        score_threshold: float = 0.0,
        k_values: tuple[int, ...] = _DEFAULT_K_VALUES,
        config_snapshot: EvalConfigSnapshot | None = None,
    ) -> None:
        self._retrieval = retrieval
        self._top_k = top_k
        self._score_threshold = score_threshold
        self._k_values = k_values
        self._config_snapshot = config_snapshot

    def run(
        self,
        samples: list[EvalSample],
        *,
        cited_indices_per_sample: list[list[int]] | None = None,
    ) -> EvalReport:
        if cited_indices_per_sample is not None and len(cited_indices_per_sample) != len(samples):
            msg = "cited_indices_per_sample length must match samples"
            raise ValueError(msg)

        config = self._config_snapshot or EvalConfigSnapshot(
            top_k=self._top_k,
            rerank_enabled=self._retrieval.reranker is not None,
            hybrid_search_enabled=False,
            score_threshold=self._score_threshold,
            retrieve_candidate_k=self._retrieval._candidate_k,  # noqa: SLF001
            chunk_size=512,
            chunk_overlap=64,
        )

        results: list[EvalSampleResult] = []
        for idx, sample in enumerate(samples):
            chunks = self._retrieval.retrieve(
                sample.question,
                top_k=self._top_k,
                score_threshold=self._score_threshold if self._score_threshold > 0 else None,
            )
            retrieved_doc_ids = _dedupe_preserve_order(c.document_id for c in chunks)
            expected = set(sample.expected_doc_ids)
            recall_map = {
                str(k): recall_at_k(retrieved_doc_ids, expected, k) for k in self._k_values
            }
            sample_mrr = mrr(retrieved_doc_ids, expected)
            cite_cov: float | None = None
            if cited_indices_per_sample is not None:
                cite_cov = citation_coverage(
                    cited_indices_per_sample[idx],
                    len(chunks),
                )
            results.append(
                EvalSampleResult(
                    question=sample.question,
                    expected_doc_ids=list(sample.expected_doc_ids),
                    retrieved_doc_ids=retrieved_doc_ids,
                    recall_at_k=recall_map,
                    mrr=sample_mrr,
                    citation_coverage=cite_cov,
                )
            )

        aggregate = _aggregate_metrics(results, self._k_values)
        return EvalReport(
            config=config,
            sample_count=len(results),
            aggregate=aggregate,
            samples=results,
        )

    def run_from_file(self, dataset_path: Path) -> EvalReport:
        return self.run(load_dataset(dataset_path))


def _dedupe_preserve_order(doc_ids: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for doc_id in doc_ids:
        doc_str = str(doc_id)
        if doc_str not in seen:
            seen.add(doc_str)
            out.append(doc_str)
    return out


def _aggregate_metrics(
    results: list[EvalSampleResult],
    k_values: tuple[int, ...],
) -> dict[str, float]:
    if not results:
        return {}
    n = len(results)
    agg: dict[str, float] = {"mrr": sum(r.mrr for r in results) / n}
    for k in k_values:
        key = f"recall@{k}"
        agg[key] = sum(r.recall_at_k.get(str(k), 0.0) for r in results) / n
    cite_values = [r.citation_coverage for r in results if r.citation_coverage is not None]
    if cite_values:
        agg["citation_coverage"] = sum(cite_values) / len(cite_values)
    return agg


def config_snapshot_from_settings(settings: Settings | None = None) -> EvalConfigSnapshot:
    """Build eval config snapshot from runtime settings (IM06/IM07/IM11)."""
    cfg = settings or get_settings()
    return EvalConfigSnapshot(
        top_k=cfg.top_k,
        rerank_enabled=cfg.rerank_enabled,
        hybrid_search_enabled=cfg.hybrid_search_enabled,
        score_threshold=cfg.score_threshold,
        retrieve_candidate_k=cfg.retrieve_candidate_k,
        chunk_size=cfg.chunk_size,
        chunk_overlap=cfg.chunk_overlap,
        chinese_chunking_enabled=cfg.chinese_chunking_enabled,
        markdown_structure_chunking_enabled=cfg.markdown_structure_chunking_enabled,
    )


def create_eval_harness(
    retrieval: RetrievalService,
    settings: Settings | None = None,
) -> OfflineEvalHarness:
    """Build an offline eval harness wired to current retrieval settings."""
    cfg = settings or get_settings()
    return OfflineEvalHarness(
        retrieval=retrieval,
        top_k=cfg.top_k,
        score_threshold=cfg.score_threshold,
        config_snapshot=config_snapshot_from_settings(cfg),
    )
