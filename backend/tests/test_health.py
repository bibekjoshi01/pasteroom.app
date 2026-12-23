from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.session import get_db
from app.main import app


def test_health_returns_ok(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert isinstance(body["version"], str)


def test_ready_checks_database_and_storage(client: TestClient) -> None:
    response = client.get("/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "database": "ok",
        "storage": "ok",
        "realtime": "ok",
        "cleanup": "disabled",  # tests run cleanup by hand
    }


def test_ready_returns_503_when_database_is_down(client: TestClient) -> None:
    dead = async_sessionmaker(create_async_engine("postgresql+asyncpg://nobody:x@localhost:1/none"))

    async def broken_db():
        async with dead() as session:
            yield session

    app.dependency_overrides[get_db] = broken_db

    assert client.get("/ready").status_code == 503


def test_cors_allows_frontend_origin(client: TestClient) -> None:
    response = client.get("/health", headers={"Origin": "http://localhost:3000"})

    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"


def test_cors_rejects_unknown_origin(client: TestClient) -> None:
    response = client.get("/health", headers={"Origin": "https://evil.example"})

    assert "access-control-allow-origin" not in response.headers


def test_health_checks_share_a_rate_limit(client: TestClient) -> None:
    # 20 a minute per IP across /health, /ready and /health/cleanup together.
    paths = ["/health", "/ready", "/health/cleanup"]
    for n in range(20):
        assert client.get(paths[n % 3]).status_code == 200

    blocked = client.get("/health")

    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0
    assert client.get("/robots.txt").status_code == 200  # not a health check


def test_containers_own_health_check_is_not_limited() -> None:
    # Docker's HEALTHCHECK calls from 127.0.0.1 inside the container.
    with TestClient(app, client=("127.0.0.1", 50000)) as local:
        for _ in range(25):
            assert local.get("/health").status_code == 200
