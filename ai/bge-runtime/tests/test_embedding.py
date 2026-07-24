import math

import pytest

from app.embedding import BgeM3EmbeddingModel


class Encoded:
    def __init__(self, vectors: list[list[float]]) -> None:
        self._vectors = vectors

    def encode(self, *args, **kwargs) -> list[list[float]]:
        return self._vectors


@pytest.mark.parametrize(
    "vectors",
    [
        [[1.0]],
        [[math.nan, *([0.0] * 1023)]],
        [[0.0] * 1024],
    ],
)
def test_embedding_rejects_invalid_shape_finite_or_norm(vectors: list[list[float]]) -> None:
    model = BgeM3EmbeddingModel(
        "BAAI/bge-m3",
        "5617a9f",
        device="cuda",
        batch_size=1,
        loader=lambda *args, **kwargs: Encoded(vectors),
        device_validator=lambda device: None,
    )

    with pytest.raises(ValueError):
        model._embed_sync(["질문"])
