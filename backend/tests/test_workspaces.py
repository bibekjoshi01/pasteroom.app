import pytest
from fastapi.testclient import TestClient

from app.services.workspace import CODE_ALPHABET, CODE_LENGTH


def test_create_workspace_returns_valid_code(client: TestClient) -> None:
    response = client.post("/api/v1/workspaces")

    assert response.status_code == 201
    body = response.json()
    assert len(body["code"]) == CODE_LENGTH
    assert set(body["code"]) <= set(CODE_ALPHABET)
    assert "created_at" in body
    assert "id" not in body  # internal id is not exposed


def test_get_workspace_round_trip(client: TestClient) -> None:
    code = client.post("/api/v1/workspaces").json()["code"]

    response = client.get(f"/api/v1/workspaces/{code}")

    assert response.status_code == 200
    assert response.json()["code"] == code


def test_get_workspace_is_case_insensitive(client: TestClient) -> None:
    code = client.post("/api/v1/workspaces").json()["code"]

    assert client.get(f"/api/v1/workspaces/{code.upper()}").status_code == 200


def test_get_unknown_workspace_returns_404(client: TestClient) -> None:
    response = client.get("/api/v1/workspaces/doesnotexist")

    assert response.status_code == 404


def test_codes_are_unique(client: TestClient) -> None:
    codes = {client.post("/api/v1/workspaces").json()["code"] for _ in range(20)}

    assert len(codes) == 20


def test_code_collision_is_retried(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = client.post("/api/v1/workspaces").json()["code"]
    # The next generator call collides with `first`, then yields a fresh code.
    codes = iter([first, "newcode22"[:CODE_LENGTH]])
    monkeypatch.setattr("app.services.workspace.generate_code", lambda: next(codes))

    response = client.post("/api/v1/workspaces")

    assert response.status_code == 201
    assert response.json()["code"] != first
