"""M7 BGE embedder tests (offline mock backend)."""

from __future__ import annotations

import importlib.util
import math
from collections.abc import Generator
from unittest.mock import MagicMock

import pytest

from app.config import Settings, reset_settings
from app.dependencies import create_dependencies, get_container, reset_container
from app.interfaces import IEmbedder
from app.services.embedding_bge import (
    BGE_DIM,
    DEFAULT_QUERY_INSTRUCTION,
    HF_DEFAULT_BGE_MODEL,
    BgeEmbedder,
    MockBgeBackend,
    SentenceTransformerBgeBackend,
    _digest_to_vector,
    create_bge_embedder,
    reset_bge_embedder_cache,
    resolve_bge_device,
    resolve_bge_model_path,
    sentence_transformers_available,
)


def _cuda_module_without_gpu() -> type:
    return type("C", (), {"is_available": staticmethod(lambda: False)})


@pytest.fixture(autouse=True)
def _clear_embedder_singleton() -> Generator[None, None, None]:
    reset_bge_embedder_cache()
    yield
    reset_bge_embedder_cache()


@pytest.fixture
def mock_backend() -> MockBgeBackend:
    return MockBgeBackend()


@pytest.fixture
def embedder(mock_backend: MockBgeBackend) -> BgeEmbedder:
    return BgeEmbedder(mock_backend)


def test_dim_is_1024(embedder: BgeEmbedder) -> None:
    assert embedder.dim == BGE_DIM == 1024


def test_embed_documents_empty(embedder: BgeEmbedder) -> None:
    assert embedder.embed_documents([]) == []


def test_embed_documents_vector_shape_and_finite(embedder: BgeEmbedder) -> None:
    vectors = embedder.embed_documents(["hello", "world"])
    assert len(vectors) == 2
    for vector in vectors:
        assert len(vector) == BGE_DIM
        assert all(math.isfinite(v) for v in vector)


def test_embed_query_vector_shape_and_finite(embedder: BgeEmbedder) -> None:
    vector = embedder.embed_query("query text")
    assert len(vector) == BGE_DIM
    assert all(math.isfinite(v) for v in vector)


def test_query_and_documents_share_vector_space(embedder: BgeEmbedder) -> None:
    text = "shared phrase"
    doc_vec = embedder.embed_documents([text])[0]
    query_vec = embedder.embed_query(text)
    assert doc_vec == query_vec


def test_different_texts_produce_different_vectors(embedder: BgeEmbedder) -> None:
    a, b = embedder.embed_documents(["alpha", "beta"])
    assert a != b


def test_runtime_checkable_protocol(embedder: BgeEmbedder) -> None:
    assert isinstance(embedder, IEmbedder)


def test_vector_to_list_rejects_non_list() -> None:
    from app.services.embedding_bge import _vector_to_list

    with pytest.raises(TypeError, match="Expected list-like"):
        _vector_to_list(42)


def test_digest_to_vector_normalized() -> None:
    vector = _digest_to_vector("sample")
    norm = math.sqrt(sum(v * v for v in vector))
    assert math.isclose(norm, 1.0, rel_tol=1e-6)


def test_create_bge_embedder_mock_singleton() -> None:
    first = create_bge_embedder(model_path="./models/bge-m3", use_mock=True)
    second = create_bge_embedder(model_path="./models/bge-m3", use_mock=True)
    assert first is second


def test_create_bge_embedder_auto_mock_when_package_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.services.embedding_bge.sentence_transformers_available",
        lambda: False,
    )
    embedder = create_bge_embedder(model_path="./models/bge-m3", use_mock=False)
    text = "offline fallback"
    assert embedder.embed_query(text) == embedder.embed_documents([text])[0]


def test_resolve_bge_device_auto_uses_cpu_when_no_cuda(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    torch_mod = pytest.importorskip("torch")
    monkeypatch.setattr(torch_mod, "cuda", _cuda_module_without_gpu())
    assert resolve_bge_device("auto") == "cpu"
    assert resolve_bge_device("cpu") == "cpu"


def test_resolve_bge_device_cuda_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    torch_mod = pytest.importorskip("torch")
    monkeypatch.setattr(torch_mod, "cuda", _cuda_module_without_gpu())
    assert resolve_bge_device("cuda") == "cpu"


def test_resolve_bge_model_path_hf_id() -> None:
    assert resolve_bge_model_path("BAAI/bge-m3") == "BAAI/bge-m3"


def test_resolve_bge_model_path_missing_local_falls_back() -> None:
    assert resolve_bge_model_path("./models/bge-m3-not-here") == HF_DEFAULT_BGE_MODEL


def test_resolve_bge_model_path_existing_local(tmp_path: object) -> None:
    from pathlib import Path

    root = Path(str(tmp_path))
    model_dir = root / "bge-m3"
    model_dir.mkdir()
    assert resolve_bge_model_path(str(model_dir)) == str(model_dir)


def test_sentence_transformers_available_matches_import() -> None:
    assert sentence_transformers_available() is (
        importlib.util.find_spec("sentence_transformers") is not None
    )


def test_create_bge_embedder_custom_backend_not_cached() -> None:
    custom = BgeEmbedder(MockBgeBackend())
    injected = create_bge_embedder(model_path="x", backend=MockBgeBackend())
    assert injected is not custom
    cached = create_bge_embedder(model_path="./models/bge-m3", use_mock=True)
    assert cached is not injected


def test_sentence_transformer_encode_documents_empty() -> None:
    mock_model = MagicMock()
    backend = SentenceTransformerBgeBackend("./models/bge-m3", model=mock_model)
    assert backend.encode_documents([]) == []
    mock_model.encode.assert_not_called()


def test_sentence_transformer_backend_query_instruction() -> None:
    mock_model = MagicMock()
    mock_model.encode.return_value = [0.1, 0.2, 0.3]
    backend = SentenceTransformerBgeBackend(
        "./models/bge-m3",
        model=mock_model,
        dim=3,
        use_query_instruction=True,
    )
    vector = backend.encode_query("hello")
    assert vector == [0.1, 0.2, 0.3]
    mock_model.encode.assert_called_once()
    call_text = mock_model.encode.call_args[0][0]
    assert call_text == f"{DEFAULT_QUERY_INSTRUCTION}hello"


def test_sentence_transformer_backend_no_instruction() -> None:
    mock_model = MagicMock()
    mock_model.encode.return_value = [1.0, 0.0]
    backend = SentenceTransformerBgeBackend(
        "./models/bge-m3",
        model=mock_model,
        dim=2,
        use_query_instruction=False,
    )
    backend.encode_query("plain")
    call_text = mock_model.encode.call_args[0][0]
    assert call_text == "plain"


def test_sentence_transformer_encode_documents_batch() -> None:
    import numpy as np

    mock_model = MagicMock()
    mock_model.encode.return_value = np.array([[1.0, 0.0], [0.0, 1.0]])
    backend = SentenceTransformerBgeBackend("./models/bge-m3", model=mock_model, dim=2)
    vectors = backend.encode_documents(["a", "b"])
    assert vectors == [[1.0, 0.0], [0.0, 1.0]]
    mock_model.encode.assert_called_once_with(
        ["a", "b"],
        normalize_embeddings=True,
        convert_to_numpy=True,
    )


def test_settings_bge_mock_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BGE_USE_MOCK", "true")
    reset_settings()
    settings = Settings()
    assert settings.bge_use_mock is True


def test_di_wires_mock_embedder() -> None:
    reset_container()
    deps = create_dependencies()
    assert deps.embedder is not None
    assert deps.embedder.dim == BGE_DIM
    vec = deps.embedder.embed_query("health")
    assert len(vec) == BGE_DIM


def test_container_embedder_via_health(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BGE_USE_MOCK", "true")
    reset_settings()
    reset_container()
    container = get_container()
    assert container.embedder is not None
