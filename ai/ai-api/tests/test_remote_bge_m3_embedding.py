import asyncio
import json

import httpx
import pytest

from app.adapters.remote_bge_m3_embedding import RemoteBgeM3QueryEmbedding
from app.rag.errors import RagStreamFailure


def _payload() -> dict[str, object]:
    return {
        "model": "BAAI/bge-m3",
        "revision": "5617a9f",
        "dimensions": 1024,
        "normalized": True,
        "embeddings": [[1.0, *([0.0] * 1023)]],
    }


def test_remote_embedding_validates_contract() -> None:
    async def scenario() -> None:
        def handle(request: httpx.Request) -> httpx.Response:
            assert request.url.path == "/internal/v1/embeddings"
            assert request.headers["Authorization"] == "Bearer secret"
            assert json.loads(request.content) == {
                "model": "BAAI/bge-m3",
                "revision": "5617a9f",
                "texts": ["질문"],
            }
            return httpx.Response(200, json=_payload())

        transport = httpx.MockTransport(handle)
        client = httpx.AsyncClient(transport=transport, base_url="http://embedding")
        adapter = RemoteBgeM3QueryEmbedding(
            base_url="http://embedding",
            token="secret",
            model="BAAI/bge-m3",
            revision="5617a9f",
            timeout_seconds=1,
            client=client,
        )
        vector = await adapter.embed_query("질문")
        assert len(vector) == 1024
        await client.aclose()

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("status_code", "expected_code"),
    [
        (408, "EMBEDDING_UNAVAILABLE"),
        (500, "EMBEDDING_UNAVAILABLE"),
        (401, "EMBEDDING_CONFIGURATION_ERROR"),
    ],
)
def test_remote_embedding_maps_http_failures(status_code: int, expected_code: str) -> None:
    async def scenario() -> None:
        transport = httpx.MockTransport(
            lambda request: httpx.Response(status_code, request=request)
        )
        client = httpx.AsyncClient(transport=transport, base_url="http://embedding")
        adapter = RemoteBgeM3QueryEmbedding(
            base_url="http://embedding",
            token="secret",
            model="BAAI/bge-m3",
            revision="5617a9f",
            timeout_seconds=1,
            client=client,
        )
        with pytest.raises(RagStreamFailure) as error:
            await adapter.embed_query("질문")
        assert error.value.code == expected_code
        await client.aclose()

    asyncio.run(scenario())


def test_remote_embedding_maps_transport_timeout_and_closes_owned_client() -> None:
    async def scenario() -> None:
        def timeout(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("timed out", request=request)

        transport = httpx.MockTransport(timeout)
        client = httpx.AsyncClient(transport=transport, base_url="http://embedding")
        adapter = RemoteBgeM3QueryEmbedding(
            base_url="http://embedding",
            token="secret",
            model="BAAI/bge-m3",
            revision="5617a9f",
            timeout_seconds=1,
            client=client,
        )
        with pytest.raises(RagStreamFailure) as error:
            await adapter.embed_query("질문")
        assert error.value.code == "EMBEDDING_TIMEOUT"
        await client.aclose()

        owned = RemoteBgeM3QueryEmbedding(
            base_url="http://embedding",
            token="secret",
            model="BAAI/bge-m3",
            revision="5617a9f",
            timeout_seconds=1,
        )
        owned_client = owned._client
        await owned.aclose()
        assert owned_client.is_closed

    asyncio.run(scenario())


def test_remote_embedding_rejects_wrong_dimensions() -> None:
    async def scenario() -> None:
        payload = _payload()
        payload["dimensions"] = 768
        transport = httpx.MockTransport(lambda request: httpx.Response(200, json=payload))
        client = httpx.AsyncClient(transport=transport, base_url="http://embedding")
        adapter = RemoteBgeM3QueryEmbedding(
            base_url="http://embedding",
            token="secret",
            model="BAAI/bge-m3",
            revision="5617a9f",
            timeout_seconds=1,
            client=client,
        )
        with pytest.raises(RagStreamFailure) as error:
            await adapter.embed_query("질문")
        assert error.value.code == "EMBEDDING_CONFIGURATION_ERROR"
        await client.aclose()

    asyncio.run(scenario())
