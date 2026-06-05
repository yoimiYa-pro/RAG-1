"""Session conversation export to Markdown (IM28)."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote

from app.orchestrators.rag_qa import format_position_label, format_source_label
from app.schemas.types import MessageRecord, MessageRole, SessionMeta

_ROLE_HEADINGS: dict[MessageRole, str] = {
    "user": "用户",
    "assistant": "助手",
}


def _sanitize_filename_part(value: str, *, max_len: int = 48) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value.strip())
    cleaned = re.sub(r"\s+", "_", cleaned)
    if not cleaned:
        return "session"
    return cleaned[:max_len]


def export_filename(session: SessionMeta) -> str:
    """Suggested download filename for a session export."""
    base = _sanitize_filename_part(session.title or session.id)
    return f"{base}.md"


def content_disposition_attachment(filename: str) -> str:
    """Build RFC 5987 Content-Disposition safe for non-ASCII filenames."""
    ascii_fallback = re.sub(r"[^\x20-\x7E]", "_", filename).strip() or "export.md"
    encoded = quote(filename)
    return f'attachment; filename="{ascii_fallback}"; filename*=UTF-8\'\'{encoded}'


def _format_timestamp(value: datetime | None) -> str:
    if value is None:
        return ""
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")


def _format_citation_block(item: dict[str, Any]) -> str:
    index = item.get("index", 0)
    filename = str(item.get("filename", "未知文件"))
    position_meta = item.get("position_meta") or {}
    if not isinstance(position_meta, dict):
        position_meta = {}
    snippet = str(item.get("snippet", "")).strip()
    cited = item.get("cited", True)
    source = format_source_label(filename, position_meta)
    position = format_position_label(position_meta)
    lines = [f"#### [{index}] {source}"]
    if position and position not in source:
        lines.append(f"- 位置：{position}")
    if snippet:
        lines.append("")
        lines.append("> " + snippet.replace("\n", "\n> "))
    lines.append("")
    lines.append(f"- 已在回答中引用：{'是' if cited else '否'}")
    return "\n".join(lines)


def build_session_markdown(
    *,
    session: SessionMeta,
    messages: list[MessageRecord],
    exported_at: datetime | None = None,
) -> str:
    """Assemble session title, messages, and citations into Markdown."""
    exported = exported_at or datetime.now(UTC)
    title = session.title or "未命名会话"
    lines = [
        f"# {title}",
        "",
        f"> 会话 ID: `{session.id}`  ",
        f"> 导出时间: {_format_timestamp(exported)}",
        "",
        "---",
        "",
    ]
    for msg in messages:
        heading = _ROLE_HEADINGS.get(msg.role, msg.role)
        lines.append(f"## {heading}")
        lines.append("")
        if msg.content.strip():
            lines.append(msg.content.strip())
            lines.append("")
        ts = _format_timestamp(msg.created_at)
        if ts:
            lines.append(f"*{ts}*")
            lines.append("")
        if msg.role == "assistant" and msg.citations:
            lines.append("### 引用")
            lines.append("")
            for raw in msg.citations:
                if isinstance(raw, dict):
                    lines.append(_format_citation_block(raw))
                    lines.append("")
        lines.append("---")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"
