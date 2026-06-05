"""Evaluation dataset loading (IM31)."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, Field


class EvalSample(BaseModel):
    """Single evaluation case: question with expected retrieval targets."""

    question: str
    expected_doc_ids: list[str] = Field(default_factory=list)
    expected_keywords: list[str] = Field(default_factory=list)


def load_dataset(path: Path) -> list[EvalSample]:
    """Load JSONL evaluation samples from ``path``."""
    samples: list[EvalSample] = []
    text = path.read_text(encoding="utf-8")
    for line_no, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        try:
            raw = json.loads(stripped)
            samples.append(EvalSample.model_validate(raw))
        except (json.JSONDecodeError, ValueError) as exc:
            msg = f"Invalid dataset line {line_no} in {path}: {exc}"
            raise ValueError(msg) from exc
    return samples
