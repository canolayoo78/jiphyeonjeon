from __future__ import annotations

import asyncio
import math
from collections.abc import Callable, Sequence


class BgeM3EmbeddingModel:
    """Lazy CPU BGE-M3 adapter; model loading never blocks the event loop."""

    def __init__(
        self,
        model_name: str,
        model_revision: str,
        *,
        loader: Callable[..., object] | None = None,
    ) -> None:
        self.model_name = model_name
        self.model_revision = model_revision
        self._loader = loader
        self._model: object | None = None
        self._lock = asyncio.Lock()

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts or any(not text.strip() for text in texts):
            raise ValueError("embedding input must contain non-empty text")
        async with self._lock:
            return await asyncio.to_thread(self._embed_sync, list(texts))

    def _embed_sync(self, texts: list[str]) -> list[list[float]]:
        model = self._load_model()
        encoded = model.encode(  # type: ignore[attr-defined]
            texts,
            batch_size=16,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        vectors = [[float(value) for value in row] for row in encoded]
        if len(vectors) != len(texts) or any(len(vector) != 1024 for vector in vectors):
            raise ValueError("BGE-M3 must return one 1024-dimensional vector per input")
        if any(not all(math.isfinite(value) for value in vector) for vector in vectors):
            raise ValueError("BGE-M3 returned a non-finite embedding")
        if any(math.isclose(sum(value * value for value in vector), 0.0) for vector in vectors):
            raise ValueError("BGE-M3 returned a zero embedding")
        return vectors

    def _load_model(self) -> object:
        if self._model is None:
            loader = self._loader
            if loader is None:
                try:
                    from sentence_transformers import SentenceTransformer
                except ImportError as exc:
                    raise RuntimeError(
                        "install the embedding extra with `uv sync --extra embedding`"
                    ) from exc
                loader = SentenceTransformer
            self._model = loader(
                self.model_name,
                revision=self.model_revision,
                device="cpu",
                trust_remote_code=False,
            )
        return self._model
