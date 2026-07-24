from io import BytesIO
from types import SimpleNamespace

import pytest

from app.adapters.minio_asset_reader import MinioAssetStore


class Response(BytesIO):
    def __init__(self, value: bytes):
        super().__init__(value)
        self.released = False

    def release_conn(self) -> None:
        self.released = True


class Client:
    def __init__(self, value=b"pptx", content_type="application/octet-stream"):
        self.value = value
        self.content_type = content_type
        self.response = None

    def stat_object(self, bucket, key):
        return SimpleNamespace(size=len(self.value), content_type=self.content_type)

    def get_object(self, bucket, key):
        self.response = Response(self.value)
        return self.response

async def test_reads_valid_pptx_and_releases_response() -> None:
    client = Client()
    store = MinioAssetStore(client, source_max_bytes=10)

    assert await store.read_pptx("materials", "lesson/one.pptx") == b"pptx"
    assert client.response.closed
    assert client.response.released


@pytest.mark.parametrize("key", ["../one.pptx", "/one.pptx", "C:\\one.pptx", "a\\one.pptx"])
async def test_rejects_unsafe_object_keys(key: str) -> None:
    with pytest.raises(ValueError, match="unsafe"):
        await MinioAssetStore(Client(), source_max_bytes=10).read_pptx("materials", key)


async def test_rejects_size_and_mime_before_download() -> None:
    oversized = Client(value=b"large")
    with pytest.raises(ValueError, match="size limit"):
        await MinioAssetStore(oversized, source_max_bytes=4).read_pptx(
            "materials", "one.pptx"
        )
    assert oversized.response is None

    unsupported = Client(content_type="text/plain")
    with pytest.raises(ValueError, match="content type"):
        await MinioAssetStore(unsupported, source_max_bytes=10).read_pptx(
            "materials", "one.pptx"
        )
    assert unsupported.response is None
