
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from tests.conftest import HOUR, TestSession, auth, run, test_engine
from app.services.cleanup import purge_expired
from app.storage import LocalStorage

FIVE_MIN = 300


def share_text(client: TestClient, session: dict, text_: str = "print('hi')", expires_in: int = HOUR):
    code = session["room"]["code"]
    return client.post(
        f"/api/v1/rooms/{code}/items/text",
        json={"text": text_, "sender": "Red Otter", "expires_in": expires_in},
        headers=auth(session),
    )


def upload(client: TestClient, session: dict, name: str = "notes.txt", data: bytes = b"hello", expires_in: int = HOUR):
    code = session["room"]["code"]
    return client.post(
        f"/api/v1/rooms/{code}/items/file",
        files={"file": (name, data, "text/plain")},
        data={"sender": "Red Otter", "expires_in": str(expires_in)},
        headers=auth(session),
    )


def test_share_and_list_text(client: TestClient, make_room: Callable[..., dict]) -> None:
    session = make_room()
    share_text(client, session, "first")
    created = share_text(client, session, "second")

    assert created.status_code == 201
    items = client.get(f"/api/v1/rooms/{session['room']['code']}/items", headers=auth(session)).json()
    assert [i["text"] for i in items] == ["second", "first"]  # newest first
    assert items[0]["sender"] == "Red Otter"
    assert items[0]["kind"] == "text" and items[0]["file"] is None


def test_blank_or_huge_text_is_rejected(client: TestClient, make_room: Callable[..., dict]) -> None:
    session = make_room()

    assert share_text(client, session, "   ").status_code == 422
    assert share_text(client, session, "x" * 100_001).status_code == 422


def test_item_cannot_outlive_its_room(client: TestClient, make_room: Callable[..., dict]) -> None:
    session = make_room(expires_in=FIVE_MIN)

    item = share_text(client, session, expires_in=24 * HOUR).json()

    assert item["expires_at"] == session["room"]["expires_at"]


def test_file_upload_and_download(client: TestClient, make_room: Callable[..., dict]) -> None:
    session = make_room()

    item = upload(client, session, "report.pdf", b"%PDF-1.4 data").json()

    assert item["kind"] == "file"
    assert item["file"] == {"name": "report.pdf", "size": 13, "content_type": "text/plain"}
    response = client.get(
        f"/api/v1/rooms/{session['room']['code']}/items/{item['id']}/file", headers=auth(session)
    )
    assert response.status_code == 200
    assert response.content == b"%PDF-1.4 data"
    # Always downloaded, never rendered in the browser (prevents stored XSS).
    assert response.headers["content-disposition"].startswith("attachment")
    assert response.headers["x-content-type-options"] == "nosniff"


def test_download_needs_a_token(client: TestClient, make_room: Callable[..., dict]) -> None:
    session = make_room()
    item = upload(client, session).json()

    response = client.get(f"/api/v1/rooms/{session['room']['code']}/items/{item['id']}/file")

    assert response.status_code == 401


def test_filename_cannot_escape_storage(client: TestClient, make_room: Callable[..., dict], storage: LocalStorage) -> None:
    session = make_room()

    item = upload(client, session, "../../evil.sh", b"rm -rf /").json()

    # Stored under our own UUID path; the name is only metadata.
    assert not (storage.root.parent / "evil.sh").exists()
    assert len(list(storage.root.rglob("*"))) == 2  # room dir + one file
    assert item["file"]["name"] == "evil.sh"  # directories stripped from the label too


def test_oversize_file_is_rejected_and_not_kept(
    client: TestClient, make_room: Callable[..., dict], storage: LocalStorage, monkeypatch
) -> None:
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "max_upload_bytes", 10)
    session = make_room()

    response = upload(client, session, data=b"x" * 11)

    assert response.status_code == 413
    assert not any(p.is_file() for p in storage.root.rglob("*"))
    items = client.get(f"/api/v1/rooms/{session['room']['code']}/items", headers=auth(session)).json()
    assert items == []


def test_delete_item_removes_row_and_file(client: TestClient, make_room: Callable[..., dict], storage: LocalStorage) -> None:
    session = make_room()
    code = session["room"]["code"]
    item = upload(client, session).json()

    assert client.delete(f"/api/v1/rooms/{code}/items/{item['id']}", headers=auth(session)).status_code == 204
    assert client.get(f"/api/v1/rooms/{code}/items", headers=auth(session)).json() == []
    assert not any(p.is_file() for p in storage.root.rglob("*"))
    assert client.delete(f"/api/v1/rooms/{code}/items/{item['id']}", headers=auth(session)).status_code == 404


def test_cannot_touch_another_rooms_item(client: TestClient, make_room: Callable[..., dict]) -> None:
    mine, theirs = make_room(), make_room()
    their_item = share_text(client, theirs).json()

    response = client.delete(
        f"/api/v1/rooms/{mine['room']['code']}/items/{their_item['id']}", headers=auth(mine)
    )

    assert response.status_code == 404


def test_cleanup_deletes_expired_items_rooms_and_files(
    client: TestClient, make_room: Callable[..., dict], storage: LocalStorage
) -> None:
    keep = make_room(code="keep")
    gone = make_room(code="gone")
    upload(client, keep, "stays.txt")
    upload(client, keep, "expires.txt")
    upload(client, gone, "in-expired-room.txt")

    async def expire_and_purge():
        async with test_engine.begin() as conn:
            await conn.execute(text("UPDATE items SET expires_at = now() - interval '1 s' WHERE file_name = 'expires.txt'"))
            await conn.execute(text("UPDATE rooms SET expires_at = now() - interval '1 s' WHERE code = 'gone'"))
        from tests.conftest import TestSession

        async with TestSession() as db:
            return await purge_expired(db, storage)

    purged = run(expire_and_purge())

    assert purged.rooms == 1 and purged.finished
    items = client.get("/api/v1/rooms/keep/items", headers=auth(keep)).json()
    assert [i["file"]["name"] for i in items] == ["stays.txt"]
    assert len([p for p in storage.root.rglob("*") if p.is_file()]) == 1


def join(client: TestClient, session: dict, password: str | None = None) -> dict:
    code = session["room"]["code"]
    body = {"password": password} if password else {}
    response = client.post(f"/api/v1/rooms/{code}/join", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def test_creator_is_owner_and_joiners_are_not(client: TestClient, make_room: Callable[..., dict]) -> None:
    owner = make_room()
    assert owner["is_owner"] is True
    assert join(client, owner)["is_owner"] is False


def test_items_say_whose_they_are(client: TestClient, make_room: Callable[..., dict]) -> None:
    owner = make_room()
    guest = join(client, owner)
    share_text(client, guest, "from guest")
    code = owner["room"]["code"]

    [as_guest] = client.get(f"/api/v1/rooms/{code}/items", headers=auth(guest)).json()
    [as_owner] = client.get(f"/api/v1/rooms/{code}/items", headers=auth(owner)).json()

    assert (as_guest["mine"], as_guest["can_delete"]) == (True, True)
    assert (as_owner["mine"], as_owner["can_delete"]) == (False, True)


def test_members_can_delete_only_their_own_items(client: TestClient, make_room: Callable[..., dict]) -> None:
    owner = make_room()
    alice, bob = join(client, owner), join(client, owner)
    code = owner["room"]["code"]
    by_alice = share_text(client, alice, "alice").json()
    by_owner = share_text(client, owner, "owner").json()

    for item in (by_alice, by_owner):
        response = client.delete(f"/api/v1/rooms/{code}/items/{item['id']}", headers=auth(bob))
        assert response.status_code == 403
        assert response.json()["detail"].startswith("You can only delete your own items")
    assert client.get(f"/api/v1/rooms/{code}/items", headers=auth(bob)).json()[0]["can_delete"] is False

    assert client.delete(f"/api/v1/rooms/{code}/items/{by_alice['id']}", headers=auth(alice)).status_code == 204


def test_owner_can_delete_anyones_items(client: TestClient, make_room: Callable[..., dict], storage: LocalStorage) -> None:
    owner = make_room()
    guest = join(client, owner)
    code = owner["room"]["code"]
    item = upload(client, guest).json()

    assert client.delete(f"/api/v1/rooms/{code}/items/{item['id']}", headers=auth(owner)).status_code == 204
    assert not storage.path_for(item_room_id(owner), item["id"]).exists()


def item_room_id(session: dict):
    # The room id isn't in the public API; read it from the database.
    async def fetch():
        async with test_engine.connect() as conn:
            return (await conn.execute(text("SELECT id FROM rooms WHERE code = :c"), {"c": session["room"]["code"]})).scalar_one()

    return run(fetch())


def test_delete_is_permanent_row_and_file(client: TestClient, make_room: Callable[..., dict], storage: LocalStorage) -> None:
    session = make_room()
    code = session["room"]["code"]
    item = upload(client, session, data=b"secret contents").json()
    path = storage.path_for(item_room_id(session), item["id"])
    assert path.read_bytes() == b"secret contents"

    assert client.delete(f"/api/v1/rooms/{code}/items/{item['id']}", headers=auth(session)).status_code == 204

    async def rows() -> int:
        async with test_engine.connect() as conn:
            return (await conn.execute(text("SELECT count(*) FROM items"))).scalar_one()

    assert run(rows()) == 0  # no soft-delete flag: the row is gone
    assert not path.exists()  # and so is the file
    assert client.get(f"/api/v1/rooms/{code}/items/{item['id']}/file", headers=auth(session)).status_code == 404


def test_file_that_cannot_be_unlinked_is_swept_later(
    client: TestClient, make_room: Callable[..., dict], storage: LocalStorage, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.services.cleanup import purge_orphan_files

    session = make_room()
    kept = upload(client, session, name="kept.txt").json()
    doomed = upload(client, session, name="doomed.txt").json()
    room_id = item_room_id(session)

    async def failing_delete(*_args) -> None:
        raise PermissionError("disk said no")

    with monkeypatch.context() as m:
        m.setattr(storage, "delete", failing_delete)
        response = client.delete(f"/api/v1/rooms/{session['room']['code']}/items/{doomed['id']}", headers=auth(session))
    assert response.status_code == 204  # deleted for everyone; the file is cleanup's job now
    assert storage.path_for(room_id, doomed["id"]).exists()

    async def sweep() -> int:
        async with TestSession() as db:
            return await purge_orphan_files(db, storage, min_age=0)

    assert run(sweep()) == 1
    assert not storage.path_for(room_id, doomed["id"]).exists()
    assert storage.path_for(room_id, kept["id"]).exists()  # files with an item are never touched


def test_text_and_files_shared_together_carry_one_batch(client: TestClient, make_room: Callable[..., dict]) -> None:
    session = make_room()
    code = session["room"]["code"]
    batch = "6f1c2b7e-3a4d-4e5f-8a9b-0c1d2e3f4a5b"

    text_item = client.post(
        f"/api/v1/rooms/{code}/items/text",
        json={"text": "see attached", "sender": "Red Otter", "expires_in": HOUR, "batch_id": batch},
        headers=auth(session),
    ).json()
    file_item = client.post(
        f"/api/v1/rooms/{code}/items/file",
        files={"file": ("a.txt", b"a", "text/plain")},
        data={"sender": "Red Otter", "expires_in": str(HOUR), "batch_id": batch},
        headers=auth(session),
    ).json()
    alone = share_text(client, session, "on its own").json()

    assert text_item["batch_id"] == file_item["batch_id"] == batch
    assert alone["batch_id"] is None
    listed = client.get(f"/api/v1/rooms/{code}/items", headers=auth(session)).json()
    assert sorted(i["batch_id"] or "" for i in listed) == ["", batch, batch]


def test_cannot_join_someone_elses_batch(client: TestClient, make_room: Callable[..., dict]) -> None:
    owner = make_room()
    code = owner["room"]["code"]
    batch = "0b6e3f1a-9c2d-4e7f-8a1b-2c3d4e5f6a7b"
    client.post(
        f"/api/v1/rooms/{code}/items/text",
        json={"text": "mine", "sender": "Owner", "expires_in": HOUR, "batch_id": batch},
        headers=auth(owner),
    )
    other = join(client, owner)

    sneaky = client.post(
        f"/api/v1/rooms/{code}/items/file",
        files={"file": ("x.txt", b"x", "text/plain")},
        data={"sender": "Owner", "expires_in": str(HOUR), "batch_id": batch},
        headers=auth(other),
    )

    assert sneaky.status_code == 201
    assert sneaky.json()["batch_id"] is None  # shared, but on its own


def test_bad_batch_id_is_rejected(client: TestClient, make_room: Callable[..., dict]) -> None:
    session = make_room()
    code = session["room"]["code"]

    bad = client.post(
        f"/api/v1/rooms/{code}/items/text",
        json={"text": "hi", "sender": "Red Otter", "expires_in": HOUR, "batch_id": "not-a-uuid"},
        headers=auth(session),
    )

    assert bad.status_code == 422


def update_text(client: TestClient, session: dict, item_id: str, new_text: str):
    code = session["room"]["code"]
    return client.patch(
        f"/api/v1/rooms/{code}/items/{item_id}",
        json={"text": new_text},
        headers=auth(session),
    )


def test_author_can_edit_own_text(client: TestClient, make_room: Callable[..., dict]) -> None:
    owner = make_room()
    item = share_text(client, owner, "original text").json()

    response = update_text(client, owner, item["id"], "updated text")

    assert response.status_code == 200, response.text
    assert response.json()["text"] == "updated text"
    assert response.json()["can_edit"] is True


def test_owner_cannot_edit_guests_text(client: TestClient, make_room: Callable[..., dict]) -> None:
    owner = make_room()
    guest = join(client, owner)
    item = share_text(client, guest, "guest text").json()

    response = update_text(client, owner, item["id"], "changed by owner")

    assert response.status_code == 403
    items = client.get(
        f"/api/v1/rooms/{owner['room']['code']}/items",
        headers=auth(owner),
    ).json()
    assert items[0]["text"] == "guest text"


def test_guest_cannot_edit_others_text(client: TestClient, make_room: Callable[..., dict]) -> None:
    owner = make_room()
    alice, bob = join(client, owner), join(client, owner)
    item = share_text(client, alice, "alice text").json()

    response = update_text(client, bob, item["id"], "changed by bob")

    assert response.status_code == 403
    items = client.get(
        f"/api/v1/rooms/{owner['room']['code']}/items",
        headers=auth(bob),
    ).json()
    assert items[0]["text"] == "alice text"
