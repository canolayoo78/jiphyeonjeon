from collections.abc import Sequence
from typing import Protocol

from app.domain import ChunkRecord, StagedMaterial


class AssetStore(Protocol):
    async def read_pptx(self, bucket: str, object_key: str) -> bytes: ...

    async def delete(self, bucket: str, object_key: str) -> None: ...


class EmbeddingModel(Protocol):
    async def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


class IndexRepository(Protocol):
    async def stage(self, material: StagedMaterial, chunks: Sequence[ChunkRecord]) -> int: ...

    async def activate(self, version_id: int) -> None: ...

    async def delete_job(self, material: StagedMaterial) -> int: ...
