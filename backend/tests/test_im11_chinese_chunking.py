"""IM11 Chinese / Markdown structure-aware chunking tests (offline)."""

from __future__ import annotations

import pytest

from app.config import Settings, get_settings, reset_settings
from app.dependencies import create_dependencies, reset_container
from app.interfaces.chunk_strategy import IChunkStrategy
from app.schemas.types import ParsedSegment
from app.services.chunk_strategy import (
    DefaultChunkStrategy,
    StructureAwareChunkStrategy,
    create_chunk_strategy,
)
from app.services.parser_langchain import chunk_segments


def _long_chinese_sentence(repeats: int = 40) -> str:
    unit = "这是中文测试句子，包含多个分句。"
    return unit * repeats


def test_default_strategy_matches_chunk_segments_helper() -> None:
    text = "x" * 400
    segments = [ParsedSegment(text=text, position_meta={"page": 1})]
    from_helper = chunk_segments(segments, chunk_size=100, chunk_overlap=10)
    from_strategy = DefaultChunkStrategy().chunk(
        segments,
        chunk_size=100,
        chunk_overlap=10,
    )
    assert [c.text for c in from_helper] == [c.text for c in from_strategy]


def test_chinese_chunking_splits_on_punctuation() -> None:
    strategy = StructureAwareChunkStrategy(
        chinese_chunking_enabled=True,
        markdown_structure_chunking_enabled=False,
    )
    sentence = "这是一句完整的中文句子。"
    text = sentence * 25
    segments = [ParsedSegment(text=text, position_meta={"paragraph": 0})]
    chunk_size = len(sentence) * 3
    chunks = strategy.chunk(segments, chunk_size=chunk_size, chunk_overlap=0)
    default_chunks = DefaultChunkStrategy().chunk(
        segments,
        chunk_size=chunk_size,
        chunk_overlap=0,
    )
    assert len(chunks) > 1
    assert all(c.text.endswith("。") for c in default_chunks)
    assert any(c.text.lstrip().startswith("。") for c in chunks[1:])
    assert "".join(c.text for c in chunks) == text
    for chunk in chunks:
        assert chunk.text.count("。") >= 1
    assert all(chunk.position_meta.get("paragraph") == 0 for chunk in chunks)


def test_chinese_vs_default_differs_on_punctuation_boundaries() -> None:
    text = _long_chinese_sentence(30)
    segments = [ParsedSegment(text=text, position_meta={})]
    default_chunks = DefaultChunkStrategy().chunk(segments, chunk_size=80, chunk_overlap=0)
    chinese_chunks = StructureAwareChunkStrategy(
        chinese_chunking_enabled=True,
        markdown_structure_chunking_enabled=False,
    ).chunk(segments, chunk_size=80, chunk_overlap=0)
    assert len(chinese_chunks) >= 1
    assert [c.text for c in default_chunks] != [c.text for c in chinese_chunks] or len(
        chinese_chunks,
    ) != len(default_chunks)


def test_markdown_header_prefix_preserved() -> None:
    md = (
        """# 总览

概述段落。

## 细节

细节第一段。细节第二段，需要足够长度才能触发二次切分。"""
        + "补充。" * 80
    )
    strategy = StructureAwareChunkStrategy(
        chinese_chunking_enabled=True,
        markdown_structure_chunking_enabled=True,
    )
    segments = [ParsedSegment(text=md, position_meta={"paragraph": 0})]
    chunks = strategy.chunk(
        segments,
        chunk_size=80,
        chunk_overlap=0,
        source_filename="guide.md",
    )
    assert chunks
    detail_chunks = [c for c in chunks if "细节" in c.text or "总览" in c.text]
    assert detail_chunks
    assert any("总览" in c.text for c in chunks)
    assert any("细节" in c.text for c in chunks)
    assert all(c.position_meta.get("header_path") or "Header 1" in c.position_meta for c in chunks)


def test_markdown_ignored_without_flag_or_wrong_extension() -> None:
    md = "# 标题\n\n正文。" * 50
    segments = [ParsedSegment(text=md, position_meta={})]
    strategy = StructureAwareChunkStrategy(
        chinese_chunking_enabled=True,
        markdown_structure_chunking_enabled=True,
    )
    without_md = strategy.chunk(
        segments,
        chunk_size=60,
        chunk_overlap=0,
        source_filename="notes.txt",
    )
    assert without_md
    assert not any(c.position_meta.get("header_path") for c in without_md)


def test_create_chunk_strategy_default_off() -> None:
    reset_settings()
    strategy = create_chunk_strategy()
    assert isinstance(strategy, DefaultChunkStrategy)


def test_create_chunk_strategy_when_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    reset_settings()
    monkeypatch.setenv("CHINESE_CHUNKING_ENABLED", "true")
    reset_settings()
    strategy = create_chunk_strategy()
    assert isinstance(strategy, StructureAwareChunkStrategy)


def test_config_snapshot_includes_im11_flags(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services.eval_harness import config_snapshot_from_settings

    reset_settings()
    monkeypatch.setenv("CHINESE_CHUNKING_ENABLED", "true")
    monkeypatch.setenv("MARKDOWN_STRUCTURE_CHUNKING_ENABLED", "true")
    reset_settings()
    snap = config_snapshot_from_settings()
    assert snap.chinese_chunking_enabled is True
    assert snap.markdown_structure_chunking_enabled is True
    reset_settings()


def test_di_uses_default_chunk_strategy_by_default() -> None:
    reset_container()
    reset_settings()
    deps = create_dependencies()
    assert deps.ingestion is not None
    strategy = deps.ingestion._chunk_strategy  # noqa: SLF001
    assert isinstance(strategy, DefaultChunkStrategy)
    reset_container()
    reset_settings()


def test_di_wires_structure_aware_when_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    reset_container()
    reset_settings()
    monkeypatch.setenv("BGE_USE_MOCK", "true")
    monkeypatch.setenv("CHINESE_CHUNKING_ENABLED", "true")
    reset_settings()
    deps = create_dependencies()
    assert deps.ingestion is not None
    strategy = deps.ingestion._chunk_strategy  # noqa: SLF001
    assert isinstance(strategy, StructureAwareChunkStrategy)
    reset_container()
    reset_settings()


def test_factory_from_settings_object() -> None:
    cfg = Settings(
        chinese_chunking_enabled=True,
        markdown_structure_chunking_enabled=False,
        allowed_upload_mime=get_settings().allowed_upload_mime,
    )
    strategy = create_chunk_strategy(cfg)
    assert isinstance(strategy, StructureAwareChunkStrategy)


def test_chunk_strategy_protocol() -> None:
    strategy: IChunkStrategy = DefaultChunkStrategy()
    assert isinstance(strategy, IChunkStrategy)
