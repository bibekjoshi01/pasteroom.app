"""Hostile or unusual input, resource limits and failure handling."""

import os
import time
import uuid
from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from tests.conftest import HOUR, TestSession, auth, run, test_engine
from app.core import rate_limit
from app.core.config import Settings, get_settings
from app.core.rate_limit import MemoryRateLimiter
from app.core.text import clean_file_name
from app.main import app
from app.services import items as item_service
from app.services.cleanup import _CLEANUP_LOCK_ID, purge_expired, purge_orphan_folders
from app.storage import LocalStorage
from tests.test_items import share_text, upload


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[..., None]]:
    """Temporarily change live settings: settings(max_room_items=2)."""

    def _set(**values: object) -> None:
        for name, value in values.items():
            monkeypatch.setattr(get_settings(), name, value)

    yield _set


# ---------- input cleaning ----------


def test_nul_and_control_characters_never_reach_the_database(
    client: TestClient, make_room: Callable[..., dict]
) -> None:
    # Postgres rejects NUL outright; before cleaning these were 500 errors.
    session = make_room(name="Net\x00works\x07 Lab")
    assert session["room"]["name"] == "Networks Lab"

    code = session["room"]["code"]
    response = client.post(
        f"/api/v1/rooms/{code}/items/text",
        json={"text": "a\x00b\n\tc", "sender": "Red\x00 Otter", "expires_in": HOUR},
        headers=auth(session),
    )
    assert response.status_code == 201
    assert response.json()["text"] == "ab\n\tc"  # newlines and tabs kept for code
    assert response.json()["sender"] == "Red Otter"


def test_name_of_only_control_characters_is_rejected(client: TestClient) -> None:
    response = client.post("/api/v1/rooms", json={"name": "\x00\x01", "expires_in": HOUR})
    assert response.status_code == 422


@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("C:\\Users\\me\\report.pdf", "report.pdf"),
        ("../../etc/passwd", "passwd"),
        ("a\x00b\r\n.txt", "ab.txt"),
        ("", "file"),
        ("...", "file"),
        (None, "file"),
    ],
)
def test_file_names_are_cleaned(raw: str | None, clean: str) -> None:
    assert clean_file_name(raw) == clean


def test_long_file_name_keeps_its_extension() -> None:
    name = clean_file_name("x" * 400 + ".tar.gz")
    assert len(name) == 255 and name.endswith(".gz")


# ---------- request size ----------


def test_chunked_upload_over_the_limit_is_cut_off(
    client: TestClient, make_room: Callable[..., dict], storage: LocalStorage, settings
) -> None:
    # (The test client buffers the body before the app sees it, so how *early*
    # the cut happens is checked against a real server, not here.)
    settings(max_upload_bytes=1024)
    session = make_room()

    def body() -> Iterator[bytes]:
        # No Content-Length: the size is only known by counting as it arrives.
        for _ in range(64):
            yield b"x" * 65536

    response = client.post(
        f"/api/v1/rooms/{session['room']['code']}/items/file",
        content=body(),
        headers={**auth(session), "Content-Type": "multipart/form-data; boundary=b"},
    )

    assert response.status_code == 413
    assert response.json()["detail"] == "Files can be at most 0 MB."
    assert not any(p.is_file() for p in storage.root.rglob("*"))


def test_oversized_json_body_is_413(client: TestClient) -> None:
    response = client.post(
        "/api/v1/rooms",
        content=b'{"name": "' + b"x" * (2 * 1024 * 1024) + b'"}',
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 413


# ---------- quotas ----------


def test_room_item_limit(client: TestClient, make_room: Callable[..., dict], settings) -> None:
    settings(max_room_items=2)
    session = make_room()
    assert share_text(client, session, "1").status_code == 201
    assert upload(client, session).status_code == 201

    for response in (share_text(client, session, "3"), upload(client, session)):
        assert response.status_code == 409
        assert "This room is full" in response.json()["detail"]


def test_room_storage_limit(client: TestClient, make_room: Callable[..., dict], storage: LocalStorage, settings) -> None:
    settings(max_room_bytes=10)
    session = make_room()
    assert upload(client, session, data=b"123456").status_code == 201

    response = upload(client, session, data=b"1234567")  # 6 + 7 > 10
    assert response.status_code == 409
    assert "remaining storage" in response.json()["detail"]
    assert len([p for p in storage.root.rglob("*") if p.is_file()]) == 1  # partial file removed


def test_upload_refused_when_disk_is_nearly_full(client: TestClient, make_room: Callable[..., dict], settings) -> None:
    settings(min_free_disk_bytes=10**18)
    response = upload(client, make_room())
    assert response.status_code == 507


def test_room_deleted_mid_request_is_404_not_500(
    client: TestClient, make_room: Callable[..., dict], monkeypatch: pytest.MonkeyPatch
) -> None:
    session = make_room()
    real_check = item_service.check_can_share

    # The share locks the room's row from this check until it commits, so this
    # is the last moment the room can vanish under it.
    async def delete_room_first(db, member) -> None:
        async with test_engine.begin() as conn:
            await conn.execute(text("DELETE FROM rooms"))
        await real_check(db, member)  # must fail cleanly

    monkeypatch.setattr(item_service, "check_can_share", delete_room_first)
    response = share_text(client, session)
    assert response.status_code == 404


# ---------- responses ----------


def test_responses_carry_security_and_no_cache_headers(client: TestClient, make_room: Callable[..., dict]) -> None:
    session = make_room()
    response = client.get(f"/api/v1/rooms/{session['room']['code']}/items", headers=auth(session))

    assert response.headers["cache-control"] == "no-store"  # private, short-lived content
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert len(response.headers["x-request-id"]) == 16
    assert response.headers["x-robots-tag"] == "noindex, nofollow"


def test_robots_txt_keeps_crawlers_off_the_api(client: TestClient) -> None:
    response = client.get("/robots.txt")
    assert response.status_code == 200
    assert response.text == "User-agent: *\nDisallow: /\n"


def test_request_id_is_echoed_when_sane(client: TestClient) -> None:
    assert client.get("/health", headers={"X-Request-ID": "abc-123"}).headers["x-request-id"] == "abc-123"
    assert client.get("/health", headers={"X-Request-ID": "x" * 200}).headers["x-request-id"] != "x" * 200


def test_unexpected_errors_are_json_without_internals(
    storage: LocalStorage, make_room: Callable[..., dict], client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    session = make_room()

    async def broken(*_args, **_kwargs):
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr(item_service, "list_items", broken)
    with TestClient(app, raise_server_exceptions=False) as raw:
        response = raw.get(f"/api/v1/rooms/{session['room']['code']}/items", headers=auth(session))

    assert response.status_code == 500
    detail = response.json()["detail"]
    assert detail.startswith("Something went wrong on our side.")
    assert "secret" not in detail and "Traceback" not in response.text


# ---------- rate limiting ----------


def test_room_lookups_are_rate_limited(client: TestClient, make_room: Callable[..., dict]) -> None:
    code = make_room()["room"]["code"]
    limit = get_settings().rate_limit_lookup_per_minute
    for _ in range(limit):
        assert client.get(f"/api/v1/rooms/{code}").status_code == 200
    assert client.get(f"/api/v1/rooms/{code}").status_code == 429


def test_rate_limiter_forgets_idle_clients(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = [1000.0]
    monkeypatch.setattr(rate_limit.time, "monotonic", lambda: clock[0])
    limiter = MemoryRateLimiter(limit=5, window_seconds=10)
    for i in range(1000):
        limiter.hit(f"10.0.{i // 256}.{i % 256}")
    assert len(limiter) == 1000

    clock[0] += 120  # all of them went quiet
    limiter.hit("10.9.9.9")
    assert len(limiter) == 1


# ---------- cleanup ----------


def test_cleanup_skips_while_another_process_holds_the_lock(storage: LocalStorage) -> None:
    async def scenario():
        async with test_engine.connect() as other:
            await other.execute(text("SELECT pg_advisory_lock(:id)"), {"id": _CLEANUP_LOCK_ID})
            try:
                async with TestSession() as db:
                    return await purge_expired(db, storage)
            finally:
                await other.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": _CLEANUP_LOCK_ID})

    purged = run(scenario())
    assert (purged.rooms, purged.items) == (0, 0)


def test_cleanup_removes_orphaned_upload_folders(
    client: TestClient, make_room: Callable[..., dict], storage: LocalStorage
) -> None:
    upload(client, make_room())
    [live_room_dir] = [p for p in storage.root.iterdir()]
    orphan = storage.root / str(uuid.uuid4())
    orphan.mkdir()
    (orphan / "leftover").write_bytes(b"x")
    stranger = storage.root / "not-a-room"
    stranger.mkdir()
    an_hour_ago = time.time() - 7200
    for path in (live_room_dir, orphan, stranger):
        os.utime(path, (an_hour_ago, an_hour_ago))

    async def sweep() -> int:
        async with TestSession() as db:
            return await purge_orphan_folders(db, storage)

    assert run(sweep()) == 1
    assert not orphan.exists()
    assert live_room_dir.exists() and stranger.exists()  # live rooms and unknown folders untouched


# ---------- configuration ----------


def test_debug_is_refused_outside_development() -> None:
    with pytest.raises(ValueError, match="DEBUG=true"):
        Settings(environment="production", debug=True)
