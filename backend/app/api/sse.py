"""SSE encoding helpers for chat streaming (M2)."""

from __future__ import annotations

import json
from typing import Any

from app.schemas.types import QAEvent


def _event_payload(event: QAEvent) -> dict[str, Any]:
    if event.event == "stage":
        return {"stage": event.stage or ""}
    if event.event == "token":
        return {"delta": event.delta or ""}
    if event.event == "citations":
        citations = event.citations or []
        cite_payload: dict[str, Any] = {
            "citations": [c.model_dump() for c in citations],
        }
        if event.cited_indices is not None:
            cite_payload["cited_indices"] = event.cited_indices
        return cite_payload
    if event.event == "done":
        payload: dict[str, Any] = {}
        if event.message_id:
            payload["message_id"] = event.message_id
        if event.content:
            payload["content"] = event.content
        if event.session_title:
            payload["session_title"] = event.session_title
        if event.followup_suggestions:
            payload["followup_suggestions"] = event.followup_suggestions
        return payload or {"message_id": ""}
    if event.event == "error":
        return {
            "code": event.code or "error",
            "message": event.message or "未知错误",
        }
    return {}


def format_sse_event(event: QAEvent) -> str:
    """Format a QAEvent as an SSE frame (event + data lines)."""
    payload = _event_payload(event)
    data = json.dumps(payload, ensure_ascii=False)
    return f"event: {event.event}\ndata: {data}\n\n"
