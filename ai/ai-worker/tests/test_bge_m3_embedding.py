import sys
from types import SimpleNamespace

import pytest

from app.adapters.bge_m3_embedding import BgeM3EmbeddingModel, ensure_device_available


class FakeModel:
    def __init__(self, vectors):
        self.vectors = vectors
        self.calls = []

    def encode(self, texts, **kwargs):
        self.calls.append((texts, kwargs))
        return self.vectors


async def test_embedding_adapter_preserves_order_and_requests_normalization() -> None:
    first_vector = [1.0] + [0.0] * 1023
    second_vector = [0.0, 1.0] + [0.0] * 1022
    fake = FakeModel([first_vector, second_vector])
    loader_calls = []

    def loader(*args, **kwargs):
        loader_calls.append((args, kwargs))
        return fake

    adapter = BgeM3EmbeddingModel(
        "BAAI/bge-m3",
        "abcdef1",
        device="cuda:0",
        batch_size=4,
        loader=loader,
        device_validator=lambda device: None,
    )

    result = await adapter.embed(["first", "second"])

    assert result == [first_vector, second_vector]
    assert loader_calls[0][1]["device"] == "cuda:0"
    assert fake.calls[0][0] == ["first", "second"]
    assert fake.calls[0][1]["batch_size"] == 4
    assert fake.calls[0][1]["normalize_embeddings"] is True


async def test_embedding_adapter_rejects_invalid_input_and_dimensions() -> None:
    adapter = BgeM3EmbeddingModel(
        "BAAI/bge-m3",
        "abcdef1",
        device="cpu",
        loader=lambda *a, **k: FakeModel([[1.0]]),
    )

    with pytest.raises(ValueError, match="non-empty"):
        await adapter.embed([])
    with pytest.raises(ValueError, match="1024"):
        await adapter.embed(["text"])


@pytest.mark.parametrize(
    ("vectors", "error"),
    [
        ([], "one 1024-dimensional"),
        ([[float("nan")] + [0.0] * 1023], "non-finite"),
        ([[0.0] * 1024], "zero"),
        ([[0.5] + [0.0] * 1023], "unit-normalized"),
    ],
)
async def test_embedding_adapter_rejects_invalid_model_output(vectors, error: str) -> None:
    adapter = BgeM3EmbeddingModel(
        "BAAI/bge-m3",
        "abcdef1",
        device="cpu",
        loader=lambda *a, **k: FakeModel(vectors),
    )

    with pytest.raises(ValueError, match=error):
        await adapter.embed(["text"])


def test_embedding_adapter_fails_at_construction_when_device_is_unavailable() -> None:
    loaded = False

    def loader(*args, **kwargs):
        nonlocal loaded
        loaded = True
        return FakeModel([])

    def reject_cuda(device: str) -> None:
        raise RuntimeError(f"requested embedding device {device} is unavailable")

    with pytest.raises(RuntimeError, match="cuda.*unavailable"):
        BgeM3EmbeddingModel(
            "BAAI/bge-m3",
            "abcdef1",
            device="cuda",
            loader=loader,
            device_validator=reject_cuda,
        )

    assert loaded is False


def test_cuda_device_validation_rejects_cpu_only_torch(monkeypatch) -> None:
    cuda = SimpleNamespace(is_available=lambda: False)
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(cuda=cuda))

    with pytest.raises(RuntimeError, match="CUDA-enabled PyTorch"):
        ensure_device_available("cuda")


def test_cuda_device_validation_rejects_missing_index(monkeypatch) -> None:
    cuda = SimpleNamespace(is_available=lambda: True, device_count=lambda: 1)
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(cuda=cuda))

    with pytest.raises(RuntimeError, match="detected 1 CUDA device"):
        ensure_device_available("cuda:1")


def test_embedding_adapter_rejects_non_positive_batch_size() -> None:
    with pytest.raises(ValueError, match="batch size"):
        BgeM3EmbeddingModel("BAAI/bge-m3", "abcdef1", batch_size=0)
