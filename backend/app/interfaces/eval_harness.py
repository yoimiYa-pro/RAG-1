"""Evaluation harness interface (IM31)."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, Field

from app.eval.dataset import EvalSample


class EvalConfigSnapshot(BaseModel):
    """Snapshot of retrieval-related settings (IM06/IM07/IM11) used during eval."""

    top_k: int
    rerank_enabled: bool
    hybrid_search_enabled: bool
    score_threshold: float
    retrieve_candidate_k: int
    chunk_size: int
    chunk_overlap: int
    chinese_chunking_enabled: bool = False
    markdown_structure_chunking_enabled: bool = False


class EvalSampleResult(BaseModel):
    """Per-question evaluation outcome."""

    question: str
    expected_doc_ids: list[str]
    retrieved_doc_ids: list[str]
    recall_at_k: dict[str, float] = Field(default_factory=dict)
    mrr: float = 0.0
    citation_coverage: float | None = None


class EvalReport(BaseModel):
    """Aggregate evaluation report."""

    config: EvalConfigSnapshot
    sample_count: int
    aggregate: dict[str, float] = Field(default_factory=dict)
    samples: list[EvalSampleResult] = Field(default_factory=list)


@runtime_checkable
class IEvalHarness(Protocol):
    """Run offline retrieval quality evaluation against a dataset."""

    def run(
        self,
        samples: list[EvalSample],
        *,
        cited_indices_per_sample: list[list[int]] | None = None,
    ) -> EvalReport:
        """Evaluate retrieval metrics for each sample and aggregate."""
        ...

    def run_from_file(self, dataset_path: Path) -> EvalReport:
        """Load dataset from disk and run evaluation."""
        ...
