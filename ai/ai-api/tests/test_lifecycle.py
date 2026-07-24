from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.runtime import RuntimeState


def test_health_and_readiness_follow_application_lifecycle() -> None:
    runtime = RuntimeState()
    app = create_app(Settings(internal_token="x" * 32), runtime)

    assert runtime.ready is False
    with TestClient(app) as client:
        assert client.get("/healthz").json() == {"status": "ok", "service": "ai-api"}
        assert client.get("/readyz").json() == {"status": "ready", "service": "ai-api"}
        assert runtime.ready is True
    assert runtime.ready is False


def test_readiness_is_unavailable_before_startup() -> None:
    runtime = RuntimeState()
    app = create_app(Settings(internal_token="x" * 32), runtime)

    with TestClient(app, raise_server_exceptions=True) as client:
        runtime.ready = False
        response = client.get("/readyz")

    assert response.status_code == 503
    assert response.json()["status"] == "not_ready"


def test_rag_resources_close_with_application_lifecycle() -> None:
    class RagResources:
        closed = False

        async def close(self) -> None:
            self.closed = True

    resources = RagResources()
    app = create_app(
        Settings(internal_token="x" * 32),
        rag_services=resources,  # type: ignore[arg-type]
    )

    with TestClient(app):
        assert resources.closed is False

    assert resources.closed is True
