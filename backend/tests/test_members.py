"""Server-side members: random tokens looked up by hash, revocable, independent of SECRET_KEY."""

import base64
import hashlib
import hmac
import json
import time
from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.config import get_settings
from app.core.security import hash_token
from tests.conftest import auth, run, test_engine
from tests.test_items import item_room_id, join, share_text


def items_url(session: dict) -> str:
    return f"/api/v1/rooms/{session['room']['code']}/items"


def leave(client: TestClient, session: dict):
    return client.post(f"/api/v1/rooms/{session['room']['code']}/leave", headers=auth(session))


def sql(query: str, **params):
    async def go():
        async with test_engine.begin() as conn:
            result = await conn.execute(text(query), params)
            return result.all() if result.returns_rows else None

    return run(go())


def test_database_keeps_only_a_hash_of_each_token(make_room: Callable[..., dict]) -> None:
    session = make_room()

    [(stored, is_owner)] = sql("SELECT token_hash, is_owner FROM room_members")

    assert stored == hash_token(session["token"])
    assert session["token"] not in stored
    assert is_owner is True


def test_a_leaked_secret_key_cannot_mint_tokens(client: TestClient, make_room: Callable[..., dict]) -> None:
    # What an attacker with SECRET_KEY could build under the old signed-token scheme.
    session = make_room(password="secret1")
    claims = {"r": str(item_room_id(session)), "e": int(time.time()) + 3600, "m": "f" * 32, "o": True}
    b64 = lambda raw: base64.urlsafe_b64encode(raw).rstrip(b"=").decode()  # noqa: E731
    payload = b64(json.dumps(claims).encode())
    key = get_settings().secret_key.encode()
    forged = f"{payload}.{b64(hmac.new(key, payload.encode(), hashlib.sha256).digest())}"

    response = client.get(items_url(session), headers={"Authorization": f"Bearer {forged}"})

    assert response.status_code == 401


def test_tokens_do_not_depend_on_secret_key(client: TestClient, make_room: Callable[..., dict], monkeypatch) -> None:
    session = make_room()
    monkeypatch.setattr(get_settings(), "secret_key", "rotated-" + "x" * 40)

    assert client.get(items_url(session), headers=auth(session)).status_code == 200


def test_leave_revokes_the_token_everywhere(client: TestClient, make_room: Callable[..., dict]) -> None:
    owner = make_room()
    guest = join(client, owner)
    share_text(client, guest, "from guest")

    assert leave(client, guest).status_code == 204

    # A copy of the token (another tab, someone who copied it) stops working too.
    assert client.get(items_url(guest), headers=auth(guest)).status_code == 401
    assert share_text(client, guest, "again").status_code == 401
    assert leave(client, guest).status_code == 401
    # Only that member: everyone else carries on, and the guest's items stay.
    [item] = client.get(items_url(owner), headers=auth(owner)).json()
    assert item["text"] == "from guest"
    [(revoked,)] = sql("SELECT count(*) FROM room_members WHERE revoked_at IS NOT NULL")
    assert revoked == 1


def test_rejoining_after_leaving_is_a_new_member(client: TestClient, make_room: Callable[..., dict]) -> None:
    owner = make_room()
    guest = join(client, owner)
    share_text(client, guest, "old item")
    leave(client, guest)

    again = join(client, owner)
    [item] = client.get(items_url(again), headers=auth(again)).json()

    assert again["token"] != guest["token"]
    assert (item["mine"], item["can_delete"]) == (False, False)


def test_owner_leaving_gives_up_owner_rights(client: TestClient, make_room: Callable[..., dict]) -> None:
    owner = make_room()
    leave(client, owner)

    assert client.get(items_url(owner), headers=auth(owner)).status_code == 401
    assert join(client, owner)["is_owner"] is False


def test_oversized_token_is_refused(client: TestClient, make_room: Callable[..., dict]) -> None:
    session = make_room()

    response = client.get(items_url(session), headers={"Authorization": "Bearer " + "a" * 5000})

    assert response.status_code == 401


def test_last_seen_is_written_at_most_once_a_minute(client: TestClient, make_room: Callable[..., dict]) -> None:
    session = make_room()
    [(first,)] = sql("SELECT last_seen_at FROM room_members")

    client.get(items_url(session), headers=auth(session))
    [(unchanged,)] = sql("SELECT last_seen_at FROM room_members")
    assert unchanged == first  # polling every few seconds doesn't write

    sql("UPDATE room_members SET last_seen_at = now() - interval '2 minutes'")
    client.get(items_url(session), headers=auth(session))
    [(updated,)] = sql("SELECT last_seen_at FROM room_members")
    assert updated > first


def test_members_are_deleted_with_their_room(client: TestClient, make_room: Callable[..., dict]) -> None:
    session = make_room()
    join(client, session)

    sql("DELETE FROM rooms WHERE code = :c", c=session["room"]["code"])

    assert sql("SELECT count(*) FROM room_members") == [(0,)]
