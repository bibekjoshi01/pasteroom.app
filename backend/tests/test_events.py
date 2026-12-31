"""Live updates over Server-Sent Events, against a real uvicorn server.

Starlette's TestClient buffers whole responses, so it can't read a stream that
never ends. These tests run the app in uvicorn on a free port instead, with the
same test database and storage as the other tests.
"""

import json
import socket
import tempfile
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import httpx2
import pytest
import uvicorn
from sqlalchemy import text

from app.db.session import get_db
from app.main import app
from app.realtime import get_hub
from app.services.cleanup import purge_expired
from app.storage import LocalStorage, get_storage
from tests.conftest import HOUR, TestSession, _override_get_db, run, test_engine


@pytest.fixture
def server() -> Iterator[httpx2.Client]:
    with tempfile.TemporaryDirectory() as tmp:
        storage = LocalStorage(Path(tmp))
        app.dependency_overrides[get_db] = _override_get_db
        app.dependency_overrides[get_storage] = lambda: storage
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
        thread = threading.Thread(target=srv.run, daemon=True)
        thread.start()
        deadline = time.monotonic() + 10
        while not srv.started:
            assert time.monotonic() < deadline, "server didn't start"
            time.sleep(0.02)
        # Short read timeout: a missing event fails the test instead of hanging it.
        with httpx2.Client(base_url=f"http://127.0.0.1:{port}", timeout=httpx2.Timeout(5.0)) as client:
            yield client
        srv.should_exit = True
        thread.join(timeout=10)
        app.dependency_overrides.clear()


def create(client: httpx2.Client, **extra) -> dict:
    response = client.post("/api/v1/rooms", json={"name": "Lab", "expires_in": HOUR, **extra})
    assert response.status_code == 201, response.text
    return response.json()


def join(client: httpx2.Client, session: dict) -> dict:
    response = client.post(f"/api/v1/rooms/{session['room']['code']}/join", json={})
    assert response.status_code == 200, response.text
    return response.json()


def auth(session: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {session['token']}"}


def share(client: httpx2.Client, session: dict, text_: str) -> dict:
    response = client.post(
        f"/api/v1/rooms/{session['room']['code']}/items/text",
        json={"text": text_, "sender": "Red Otter", "expires_in": HOUR},
        headers=auth(session),
    )
    assert response.status_code == 201, response.text
    return response.json()


def edit(client: httpx2.Client, session: dict, item_id: str, new_text: str) -> dict:
    response = client.patch(
        f"/api/v1/rooms/{session['room']['code']}/items/{item_id}",
        json={"text": new_text},
        headers=auth(session),
    )
    assert response.status_code == 200, response.text
    return response.json()


class Events:
    """Reads one event at a time from an open stream, skipping `: ping` comments."""

    def __init__(self, lines: Iterator[str]) -> None:
        self._lines = lines

    def next(self) -> tuple[str, object]:
        event, data = None, None
        for line in self._lines:
            if line.startswith(":"):
                continue
            if line.startswith("event: "):
                event = line.removeprefix("event: ")
            elif line.startswith("data: "):
                data = json.loads(line.removeprefix("data: "))
            elif line == "" and event is not None:
                return event, data
        raise EOFError("stream ended")

    def ended(self) -> bool:
        try:
            self.next()
        except EOFError:
            return True
        return False


@contextmanager
def stream(client: httpx2.Client, session: dict) -> Iterator[Events]:
    with client.stream("GET", f"/api/v1/rooms/{session['room']['code']}/events", headers=auth(session)) as response:
        assert response.status_code == 200, response.read()
        assert response.headers["content-type"].startswith("text/event-stream")
        assert response.headers["x-accel-buffering"] == "no"
        events = Events(response.iter_lines())
        # The room's state opens every stream; the items' snapshot follows.
        assert events.next()[0] == "room.updated"
        assert events.next()[0] == "polls"
        yield events


def test_stream_needs_a_valid_token(server: httpx2.Client) -> None:
    code = create(server)["room"]["code"]

    assert server.get(f"/api/v1/rooms/{code}/events").status_code == 401
    assert server.get(f"/api/v1/rooms/{code}/events", headers={"Authorization": "Bearer junk"}).status_code == 401


def test_snapshot_first_then_live_items_rendered_for_each_member(server: httpx2.Client) -> None:
    owner = create(server)
    first = share(server, owner, "already here")
    guest = join(server, owner)

    with stream(server, guest) as guest_events, stream(server, owner) as owner_events:
        assert guest_events.next() == ("snapshot", [first | {"mine": False, "can_delete": False, "can_edit": False}])
        assert owner_events.next()[0] == "snapshot"

        by_guest = share(server, guest, "from the phone")

        event, item = guest_events.next()
        assert (event, item["id"], item["mine"], item["can_delete"]) == ("item.created", by_guest["id"], True, True)
        event, item = owner_events.next()
        # Same item, rendered for the owner: not theirs, but they may delete it.
        assert (event, item["text"], item["mine"], item["can_delete"]) == ("item.created", "from the phone", False, True)

        code = owner["room"]["code"]
        assert server.delete(f"/api/v1/rooms/{code}/items/{first['id']}", headers=auth(owner)).status_code == 204
        assert guest_events.next() == ("item.deleted", {"id": first["id"]})
        assert owner_events.next() == ("item.deleted", {"id": first["id"]})


def test_text_edit_is_sent_to_every_member_with_correct_permissions(server: httpx2.Client) -> None:
    owner = create(server)
    guest = join(server, owner)
    item = share(server, guest, "original text")

    with stream(server, guest) as guest_events, stream(server, owner) as owner_events:
        guest_events.next(), owner_events.next()  # snapshots

        edit(server, guest, item["id"], "updated text")

        event, guest_item = guest_events.next()
        assert event == "item.updated"
        assert guest_item["text"] == "updated text"
        assert guest_item["can_edit"] is True

        event, owner_item = owner_events.next()
        assert event == "item.updated"
        assert owner_item["text"] == "updated text"
        assert owner_item["can_edit"] is False


def test_leaving_ends_that_members_streams_only(server: httpx2.Client) -> None:
    owner = create(server)
    guest = join(server, owner)

    with stream(server, guest) as guest_events, stream(server, owner) as owner_events:
        guest_events.next(), owner_events.next()  # snapshots

        assert server.post(f"/api/v1/rooms/{guest['room']['code']}/leave", headers=auth(guest)).status_code == 204

        assert guest_events.next() == ("member.revoked", {})
        assert guest_events.ended()
        # The owner's stream carries on.
        share(server, owner, "still here")
        assert owner_events.next()[0] == "item.created"


def test_cleanup_closes_streams_of_expired_rooms(server: httpx2.Client) -> None:
    owner = create(server)

    async def expire_and_clean() -> None:
        async with test_engine.begin() as conn:
            await conn.execute(text("UPDATE rooms SET expires_at = now() - interval '1 second'"))
        async with TestSession() as db:
            with tempfile.TemporaryDirectory() as tmp:
                await purge_expired(db, LocalStorage(Path(tmp)))

    with stream(server, owner) as events:
        events.next()
        run(expire_and_clean())
        assert events.next() == ("room.gone", {})
        assert events.ended()


def test_open_streams_hold_no_database_connection(server: httpx2.Client) -> None:
    owner = create(server)

    async def busy_connections() -> int:
        async with test_engine.connect() as conn:
            return (
                await conn.execute(
                    text(
                        "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database()"
                        " AND state LIKE 'idle in transaction%'"
                    )
                )
            ).scalar_one()

    with stream(server, owner) as a, stream(server, owner) as b, stream(server, owner) as c:
        for events in (a, b, c):
            events.next()
        assert run(busy_connections()) == 0


def test_too_many_streams_for_one_member_is_429(server: httpx2.Client, monkeypatch) -> None:
    owner = create(server)
    monkeypatch.setattr(get_hub(), "_max_per_member", 1)

    with stream(server, owner) as events:
        events.next()
        response = server.get(f"/api/v1/rooms/{owner['room']['code']}/events", headers=auth(owner))
        assert response.status_code == 429


def test_slow_subscriber_is_dropped_not_buffered_forever() -> None:
    from app.realtime import QUEUE_SIZE, Subscriber

    async def go() -> None:
        import uuid

        sub = Subscriber(room_id=uuid.uuid4(), id="m", is_owner=False, client="1.2.3.4")
        for n in range(QUEUE_SIZE + 5):
            sub.send("item.deleted", json.dumps({"id": n}))
        assert sub.closed
        assert await sub.queue.get() is None  # only the "close" marker is left

    run(go())


def test_stream_opens_with_settings_and_polls(server: httpx2.Client) -> None:
    owner = create(server)
    guest = join(server, owner)
    code = owner["room"]["code"]
    server.patch(f"/api/v1/rooms/{code}/settings", json={"owner_only": True}, headers=auth(owner))
    poll = server.post(
        f"/api/v1/rooms/{code}/polls",
        json={"question": "Lunch?", "options": ["Pizza", "Sushi"], "sender": "Red Otter"},
        headers=auth(owner),
    ).json()

    with server.stream("GET", f"/api/v1/rooms/{code}/events", headers=auth(guest)) as response:
        events = Events(response.iter_lines())
        assert events.next() == ("room.updated", {"owner_only": True, "is_owner": False})
        name, polls = events.next()
        assert name == "polls" and [p["id"] for p in polls] == [poll["id"]]
        assert events.next() == ("snapshot", [])


def test_settings_and_polls_change_live(server: httpx2.Client) -> None:
    owner = create(server)
    guest = join(server, owner)
    code = owner["room"]["code"]

    with stream(server, owner) as owner_events, stream(server, guest) as guest_events:
        assert owner_events.next()[0] == "snapshot"
        assert guest_events.next()[0] == "snapshot"

        server.patch(f"/api/v1/rooms/{code}/settings", json={"owner_only": True}, headers=auth(owner))
        # Each member hears it with their own role.
        assert owner_events.next() == ("room.updated", {"owner_only": True, "is_owner": True})
        assert guest_events.next() == ("room.updated", {"owner_only": True, "is_owner": False})

        poll = server.post(
            f"/api/v1/rooms/{code}/polls",
            json={"question": "Lunch?", "options": ["Pizza", "Sushi"], "sender": "Red Otter"},
            headers=auth(owner),
        ).json()
        name, seen = guest_events.next()
        assert name == "poll.updated" and seen["id"] == poll["id"] and seen["can_manage"] is False
        assert owner_events.next()[1]["can_manage"] is True

        pizza = poll["options"][0]["id"]
        server.put(f"/api/v1/rooms/{code}/polls/{poll['id']}/vote", json={"option_ids": [pizza]}, headers=auth(guest))
        _, for_guest = guest_events.next()
        _, for_owner = owner_events.next()
        assert for_guest["my_votes"] == [pizza] and for_owner["my_votes"] == []
        assert for_owner["options"][0]["votes"] == 1  # the admin sees results

        server.post(f"/api/v1/rooms/{code}/polls/{poll['id']}/close", headers=auth(owner))
        assert guest_events.next()[1]["closed"] is True
        assert owner_events.next()[1]["closed"] is True

        server.delete(f"/api/v1/rooms/{code}/polls/{poll['id']}", headers=auth(owner))
        assert guest_events.next() == ("poll.deleted", {"id": poll["id"]})


def test_repeated_changes_announce_nothing(server: httpx2.Client) -> None:
    owner = create(server)
    code = owner["room"]["code"]
    poll = server.post(
        f"/api/v1/rooms/{code}/polls",
        json={"question": "Lunch?", "options": ["Pizza", "Sushi"], "sender": "Red Otter"},
        headers=auth(owner),
    ).json()
    pizza = poll["options"][0]["id"]

    with stream(server, owner) as events:
        assert events.next()[0] == "snapshot"
        for _ in range(2):  # the same setting and the same vote, twice each
            server.patch(f"/api/v1/rooms/{code}/settings", json={"owner_only": False}, headers=auth(owner))
            server.put(
                f"/api/v1/rooms/{code}/polls/{poll['id']}/vote", json={"option_ids": [pizza]}, headers=auth(owner)
            )
        share(server, owner, "marker")

        # Only one event for the vote; nothing for the unchanged setting; then the marker.
        assert events.next()[0] == "poll.updated"
        name, item = events.next()
        assert name == "item.created" and item["text"] == "marker"