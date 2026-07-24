from __future__ import annotations

import asyncio
import math
from collections.abc import Callable, Sequence


def ensure_device_available(device: str) -> None:
    if not device.startswith("cuda"):
        raise RuntimeError("BGE runtime requires a CUDA device")
    import torch

    if not torch.cuda.is_available():
        raise RuntimeError(f"requested embedding device {device!r} is unavailable")
    index = 0 if device == "cuda" else int(device.split(":", 1)[1])
    if index >= torch.cuda.device_count():
        raise RuntimeError(f"requested embedding device {device!r} is unavailable")


class BgeM3EmbeddingModel:
    def __init__(
        self,
        model: str,
        revision: str,
        *,
        device: str,
        batch_size: int,
        loader: Callable[..., object] | None = None,
        device_validator: Callable[[str], None] = ensure_device_available,
    ) -> None:
        device_validator(device)
        self.model = model
        self.revision = revision
        self.device = device
        self.batch_size = batch_size
        self._loader = loader
        self._loaded: object | None = None
        self._lock = asyncio.Lock()

    async def warmup(self) -> None:
        await self.embed(["LiveClass BGE-M3 readiness probe"])

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        async with self._lock:
            return await asyncio.to_thread(self._embed_sync, list(texts))

    def _embed_sync(self, texts: list[str]) -> list[list[float]]:
        if self._loaded is None:
            loader = self._loader
            if loader is None:
                from sentence_transformers import SentenceTransformer

                loader = SentenceTransformer
            self._loaded = loader(
                self.model,
                revision=self.revision,
                device=self.device,
                trust_remote_code=False,
            )
        encoded = self._loaded.encode(  # type: ignore[attr-defined]
            texts,
            batch_size=self.batch_size,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        vectors = [[float(value) for value in row] for row in encoded]
        if len(vectors) != len(texts) or any(len(vector) != 1024 for vector in vectors):
            raise ValueError("BGE-M3 returned an invalid embedding shape")
        for vector in vectors:
            if not all(math.isfinite(value) for value in vector):
                raise ValueError("BGE-M3 returned a non-finite embedding")
            norm = math.fsum(value * value for value in vector)
            if not math.isclose(norm, 1.0, rel_tol=1e-4, abs_tol=1e-4):
                raise ValueError("BGE-M3 returned a non-normalized embedding")
        return vectors
