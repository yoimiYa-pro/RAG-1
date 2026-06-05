"""Evaluation API (IM31, default OFF)."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException

from app.api.deps import EvalHarnessDep
from app.config import get_settings
from app.interfaces.eval_harness import EvalReport

router = APIRouter(prefix="/eval", tags=["eval"])


@router.post("/run", response_model=EvalReport)
def run_evaluation(harness: EvalHarnessDep) -> EvalReport:
    """Run offline evaluation against the configured dataset (requires ``eval_enabled``)."""
    settings = get_settings()
    dataset_path = Path(settings.eval_dataset_path)
    if not dataset_path.is_file():
        raise HTTPException(status_code=404, detail=f"Dataset not found: {dataset_path}")
    return harness.run_from_file(dataset_path)
