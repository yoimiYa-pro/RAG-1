"""Call metrics recording (IM15)."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING

from app.interfaces.metrics_sink import IMetricsSink

if TYPE_CHECKING:
    from app.config import Settings

logger = logging.getLogger("rag_kb.metrics")
_metrics_debug = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class CallMetric:
    """Single operation metric snapshot."""

    op: str
    duration_ms: float
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    hit_count: int | None = None


class LoggingMetricsSink:
    """Default sink: emit structured metrics to ``rag_kb.metrics`` logger."""

    def record(self, metric: CallMetric) -> None:
        logger.info(
            "call_metric op=%s duration_ms=%.2f prompt_tokens=%s completion_tokens=%s hit_count=%s",
            metric.op,
            metric.duration_ms,
            metric.prompt_tokens,
            metric.completion_tokens,
            metric.hit_count,
        )


class NullMetricsSink:
    """No-op sink for tests or explicit disable."""

    def record(self, metric: CallMetric) -> None:
        return


def create_metrics_sink(settings: Settings) -> IMetricsSink | None:
    """Build metrics sink when ``metrics_enabled``; otherwise ``None`` (zero overhead)."""
    if not settings.metrics_enabled:
        return None
    return LoggingMetricsSink()


def safe_record(sink: IMetricsSink | None, metric: CallMetric) -> None:
    """Best-effort record; failures are swallowed and logged at debug."""
    if sink is None:
        return
    try:
        sink.record(metric)
    except Exception:
        _metrics_debug.debug("metrics record failed", exc_info=True)


def elapsed_ms(start: float) -> float:
    """Milliseconds elapsed since ``perf_counter`` start."""
    return (time.perf_counter() - start) * 1000.0
