from __future__ import annotations

import asyncio
from pathlib import PurePosixPath, PureWindowsPath
from typing import Protocol


_PPTX_MIME_TYPES = {
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "application/octet-stream",
}


class ObjectStoreClient(Protocol):
    def stat_object(self, bucket: str, object_key: str): ...

    def get_object(self, bucket: str, object_key: str): ...

    def remove_object(self, bucket: str, object_key: str): ...


class MinioAssetStore:
    def __init__(self, client: ObjectStoreClient, *, source_max_bytes: int) -> None:
        if source_max_bytes <= 0:
            raise ValueError("source_max_bytes must be positive")
        self._client = client
        self._source_max_bytes = source_max_bytes

    async def read_pptx(self, bucket: str, object_key: str) -> bytes:
        _validate_reference(bucket, object_key)
        return await asyncio.to_thread(self._read_sync, bucket, object_key)

    async def delete(self, bucket: str, object_key: str) -> None:
        _validate_reference(bucket, object_key)
        await asyncio.to_thread(self._client.remove_object, bucket, object_key)

    def _read_sync(self, bucket: str, object_key: str) -> bytes:
        metadata = self._client.stat_object(bucket, object_key)
        size = int(metadata.size)
        content_type = (metadata.content_type or "").split(";", 1)[0].strip().lower()
        if size <= 0:
            raise ValueError("PPTX object is empty")
        if size > self._source_max_bytes:
            raise ValueError("PPTX object exceeds the configured size limit")
        if content_type not in _PPTX_MIME_TYPES:
            raise ValueError("unsupported PPTX content type")

        response = self._client.get_object(bucket, object_key)
        try:
            source = response.read(self._source_max_bytes + 1)
        finally:
            response.close()
            response.release_conn()
        if len(source) != size:
            raise ValueError("PPTX object size changed or download was incomplete")
        return source


def _validate_reference(bucket: str, object_key: str) -> None:
    if not bucket or not object_key or not object_key.lower().endswith(".pptx"):
        raise ValueError("a bucket and .pptx object key are required")
    posix_path = PurePosixPath(object_key)
    windows_path = PureWindowsPath(object_key)
    if (
        "\\" in object_key
        or posix_path.is_absolute()
        or windows_path.is_absolute()
        or bool(windows_path.drive)
        or ".." in posix_path.parts
    ):
        raise ValueError("unsafe object key")
