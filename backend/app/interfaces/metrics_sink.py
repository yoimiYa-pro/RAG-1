"""Metrics sink interface (IM15)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from app.services.metrics import CallMetric


@runtime_checkable
class IMetricsSink(Protocol):
    """Records call-level metrics (token usage, latency, hit counts)."""

    def record(self, metric: CallMetric) -> None:
        """Persist or emit a single call metric."""
        ...
