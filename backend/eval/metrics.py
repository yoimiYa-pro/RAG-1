"""Re-export evaluation metrics for offline CLI (IM31)."""

from app.eval.metrics import citation_coverage, mrr, recall_at_k

__all__ = ["citation_coverage", "mrr", "recall_at_k"]
