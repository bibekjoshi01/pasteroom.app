import re
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from tests.conftest import HOUR, auth, run
from app.core.limits import GENERATED_CODE_ALPHABET, GENERATED_CODE_LENGTH


def test_create_public_room_with_generated_code(make_room: Callable[..., dict]) -> None:
    session = make_room(name="  Networks lab  ")
    room = session["room"]

    assert room["name"] == "Networks lab"  # surrounding whitespace trimmed
    assert len(room["code"]) == GENERATED_CODE_LENGTH
    assert set(room["code"]) <= set(GENERATED_CODE_ALPHABET)
    assert room["is_protected"] is False
    assert session["token"]
    assert "password" not in str(room) and "id" not in room


def test_custom_code_is_normalized(make_room: Callable[..., dict]) -> None:
    assert make_room(code=" Lab3 ")["room"]["code"] == "lab3"


def test_duplicate_code_is_409(client: TestClient, make_room: Callable[..., dict]) -> None:
    make_room(code="lab3")

    response = client.post("/api/v1/rooms", json={"name": "Other", "code": "LAB3", "expires_in": HOUR})

    assert response.status_code == 409


@pytest.mark.parametrize(
    "body",
    [
        {"name": "", "expires_in": HOUR},
        {"name": "x" * 41, "expires_in": HOUR},
        {"name": "Lab", "expires_in": 999},  # not an offered choice
        {"name": "Lab", "expires_in": 48 * HOUR},  # over the 24h cap
        {"name": "Lab", "code": "ab", "expires_in": HOUR},
        {"name": "Lab", "code": "lab#3", "expires_in": HOUR},
        {"name": "Lab", "password": "abc", "expires_in": HOUR},
    ],
)
def test_invalid_room_is_422(client: TestClient, body: dict) -> None:
    assert client.post("/api/v1/rooms", json=body).status_code == 422


def test_get_room_details(client: TestClient, make_room: Callable[..., dict]) -> None:
    code = make_room(name="Lab", password="secret1")["room"]["code"]

    body = client.get(f"/api/v1/rooms/{code.upper()}").json()

    assert body["name"] == "Lab"
    assert body["is_protected"] is True


def test_unknown_room_is_404(client: TestClient) -> None:
    assert client.get("/api/v1/rooms/nope1234").status_code == 404


def test_join_public_room(client: TestClient, make_room: Callable[..., dict]) -> None:
    code = make_room()["room"]["code"]

    response = client.post(f"/api/v1/rooms/{code}/join", json={})

    assert response.status_code == 200
    assert response.json()["token"]


def test_join_protected_room_requires_the_right_password(client: TestClient, make_room: Callable[..., dict]) -> None:
    code = make_room(password="secret1")["room"]["code"]

    assert client.post(f"/api/v1/rooms/{code}/join", json={}).status_code == 401
    assert client.post(f"/api/v1/rooms/{code}/join", json={"password": "wrong"}).status_code == 401
    assert client.post(f"/api/v1/rooms/{code}/join", json={"password": "secret1"}).status_code == 200


def test_token_only_works_for_its_own_room(client: TestClient, make_room: Callable[..., dict]) -> None:
    first, second = make_room(), make_room()

    response = client.get(f"/api/v1/rooms/{second['room']['code']}/items", headers=auth(first))

    assert response.status_code == 401


def test_items_need_a_token(client: TestClient, make_room: Callable[..., dict]) -> None:
    code = make_room()["room"]["code"]

    assert client.get(f"/api/v1/rooms/{code}/items").status_code == 401
    assert client.get(f"/api/v1/rooms/{code}/items", headers={"Authorization": "Bearer junk"}).status_code == 401


def test_expired_room_is_gone_and_its_code_is_reusable(client: TestClient, make_room: Callable[..., dict]) -> None:
    session = make_room(code="lab3")
    expire_room("lab3")

    assert client.get("/api/v1/rooms/lab3").status_code == 404
    assert client.get("/api/v1/rooms/lab3/items", headers=auth(session)).status_code == 404
    assert make_room(code="lab3")["room"]["code"] == "lab3"


def test_join_attempts_are_rate_limited(client: TestClient, make_room: Callable[..., dict]) -> None:
    from app.api.deps import join_limiter

    code = make_room(password="secret1")["room"]["code"]
    statuses = [
        client.post(f"/api/v1/rooms/{code}/join", json={"password": "guess"}).status_code
        for _ in range(join_limiter.limit + 1)
    ]

    assert statuses[:-1] == [401] * join_limiter.limit
    assert statuses[-1] == 429


def expire_room(code: str) -> None:
    from sqlalchemy import text

    from tests.conftest import test_engine

    async def _expire() -> None:
        async with test_engine.begin() as conn:
            await conn.execute(
                text("UPDATE rooms SET expires_at = now() - interval '1 second' WHERE code = :c"), {"c": code}
            )
            await conn.execute(
                text("UPDATE items SET expires_at = now() - interval '1 second' WHERE room_id IN (SELECT id FROM rooms WHERE code = :c)"),
                {"c": code},
            )

    run(_expire())


def test_codes_never_contain_look_alikes() -> None:
    from app.services.rooms import generate_code

    assert not any(re.search(r"[01ilo]", generate_code()) for _ in range(200))
