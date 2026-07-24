import math

import pytest

from app.adapters.bge_m3_embedding import BgeM3EmbeddingModel


class FakeModel:
    def __init__(self, vectors):
        self.vectors = vectors
        self.calls = []

    def encode(self, texts, **kwargs):
        self.calls.append((texts, kwargs))
        return self.vectors


async def test_embedding_adapter_preserves_order_and_requests_normalization() -> None:
    vector = [1 / math.sqrt(1024)] * 1024
    fake = FakeModel([vector, vector])
    adapter = BgeM3EmbeddingModel("BAAI/bge-m3", "abcdef1", loader=lambda *a, **k: fake)

    result = await adapter.embed(["first", "second"])

    assert result == [vector, vector]
    assert fake.calls[0][0] == ["first", "second"]
    assert fake.calls[0][1]["normalize_embeddings"] is True


async def test_embedding_adapter_rejects_invalid_input_and_dimensions() -> None:
    adapter = BgeM3EmbeddingModel("BAAI/bge-m3", "abcdef1", loader=lambda *a, **k: FakeModel([[1.0]]))

    with pytest.raises(ValueError, match="non-empty"):
        await adapter.embed([])
    with pytest.raises(ValueError, match="1024"):
        await adapter.embed(["text"])
