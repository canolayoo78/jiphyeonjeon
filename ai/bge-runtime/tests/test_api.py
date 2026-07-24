from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


class FakeEmbedding:
    model = "BAAI/bge-m3"
    revision = "5617a9f"

    async def warmup(self) -> None:
        return None

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [[float(index), *([0.0] * 1023)] for index, _ in enumerate(texts, start=1)]


def test_authenticated_embedding_contract_preserves_order_and_shape() -> None:
    token = "x" * 32
    app = create_app(Settings(internal_token=token), FakeEmbedding())  # type: ignore[arg-type]
    with TestClient(app) as client:
        response = client.post(
            "/internal/v1/embeddings",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "model": "BAAI/bge-m3",
                "revision": "5617a9f",
                "texts": ["첫 번째", "두 번째"],
            },
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["dimensions"] == 1024
    assert payload["normalized"] is True
    assert len(payload["embeddings"]) == 2
    assert all(len(vector) == 1024 for vector in payload["embeddings"])
    assert [vector[0] for vector in payload["embeddings"]] == [1.0, 2.0]


def test_embedding_endpoint_requires_authentication() -> None:
    app = create_app(Settings(internal_token="x" * 32), FakeEmbedding())  # type: ignore[arg-type]
    with TestClient(app) as client:
        response = client.post(
            "/internal/v1/embeddings",
            json={"model": "BAAI/bge-m3", "revision": "5617a9f", "texts": ["질문"]},
        )
    assert response.status_code == 401


def test_embedding_endpoint_rejects_wrong_bearer_token() -> None:
    app = create_app(Settings(internal_token="x" * 32), FakeEmbedding())  # type: ignore[arg-type]
    with TestClient(app) as client:
        response = client.post(
            "/internal/v1/embeddings",
            headers={"Authorization": "Bearer wrong"},
            json={"model": "BAAI/bge-m3", "revision": "5617a9f", "texts": ["질문"]},
        )
    assert response.status_code == 401


def test_model_revision_mismatch_is_rejected() -> None:
    token = "x" * 32
    app = create_app(Settings(internal_token=token), FakeEmbedding())  # type: ignore[arg-type]
    with TestClient(app) as client:
        response = client.post(
            "/internal/v1/embeddings",
            headers={"Authorization": f"Bearer {token}"},
            json={"model": "BAAI/bge-m3", "revision": "wrong", "texts": ["질문"]},
        )
    assert response.status_code == 409


def test_embedding_endpoint_enforces_batch_and_text_limits() -> None:
    token = "x" * 32
    settings = Settings(internal_token=token, max_batch_size=1, max_text_chars=3)
    app = create_app(settings, FakeEmbedding())  # type: ignore[arg-type]
    headers = {"Authorization": f"Bearer {token}"}

    with TestClient(app) as client:
        oversized_batch = client.post(
            "/internal/v1/embeddings",
            headers=headers,
            json={"model": settings.model, "revision": settings.revision, "texts": ["가", "나"]},
        )
        oversized_text = client.post(
            "/internal/v1/embeddings",
            headers=headers,
            json={"model": settings.model, "revision": settings.revision, "texts": ["가나다라"]},
        )

    assert oversized_batch.status_code == 413
    assert oversized_text.status_code == 422
