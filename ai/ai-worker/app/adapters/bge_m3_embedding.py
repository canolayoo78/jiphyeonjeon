from __future__ import annotations

import asyncio
import math
from collections.abc import Callable, Sequence


def ensure_device_available(device: str) -> None:
    if not device.startswith("cuda"):
        return

    try:
        import torch
    except ImportError as exc:
        raise RuntimeError(
            "CUDA embedding requires the embedding extra; run `uv sync --extra embedding`"
        ) from exc

    if not torch.cuda.is_available():
        raise RuntimeError(
            f"requested embedding device {device!r} is unavailable; "
            "install CUDA-enabled PyTorch and check the NVIDIA driver"
        )

    device_index = 0 if device == "cuda" else int(device.split(":", maxsplit=1)[1])
    device_count = torch.cuda.device_count()
    if device_index >= device_count:
        raise RuntimeError(
            f"requested embedding device {device!r} is unavailable; "
            f"detected {device_count} CUDA device(s)"
        )


class BgeM3EmbeddingModel:
    """Lazy BGE-M3 adapter; model loading and inference never block the event loop."""

    def __init__(
        self,
        model_name: str,
        model_revision: str,
        *,
        device: str = "cpu",
        batch_size: int = 4,
        loader: Callable[..., object] | None = None,
        device_validator: Callable[[str], None] = ensure_device_available,
    ) -> None:
        if batch_size < 1:
            raise ValueError("embedding batch size must be positive")
        self.model_name = model_name
        self.model_revision = model_revision
        self.device = device
        self.batch_size = batch_size
        self._loader = loader
        self._device_validator = device_validator
        self._device_validator(self.device)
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
            batch_size=self.batch_size,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        vectors = [[float(value) for value in row] for row in encoded]
        if len(vectors) != len(texts) or any(len(vector) != 1024 for vector in vectors):
            raise ValueError("BGE-M3 must return one 1024-dimensional vector per input")
        if any(not all(math.isfinite(value) for value in vector) for vector in vectors):
            raise ValueError("BGE-M3 returned a non-finite embedding")
        squared_norms = [sum(value * value for value in vector) for vector in vectors]
        if any(math.isclose(norm, 0.0) for norm in squared_norms):
            raise ValueError("BGE-M3 returned a zero embedding")
        if any(not math.isclose(norm, 1.0, rel_tol=1e-4, abs_tol=1e-4) for norm in squared_norms):
            raise ValueError("BGE-M3 must return unit-normalized embeddings")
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
                device=self.device,
                trust_remote_code=False,
            )
        return self._model
