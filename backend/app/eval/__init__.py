"""Offline evaluation utilities (IM31)."""

from app.eval.dataset import EvalSample, load_dataset
from app.eval.metrics import citation_coverage, mrr, recall_at_k

__all__ = [
    "EvalSample",
    "citation_coverage",
    "load_dataset",
    "mrr",
    "recall_at_k",
]
