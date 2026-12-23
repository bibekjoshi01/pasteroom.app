from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy import text

from tests.conftest import HOUR, auth, run, test_engine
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
    assert item["file"]["name"] == "../../evil.sh"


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

    async def expire_and_purge() -> tuple[int, int]:
        async with test_engine.begin() as conn:
            await conn.execute(text("UPDATE items SET expires_at = now() - interval '1 s' WHERE file_name = 'expires.txt'"))
            await conn.execute(text("UPDATE rooms SET expires_at = now() - interval '1 s' WHERE code = 'gone'"))
        from tests.conftest import TestSession

        async with TestSession() as db:
            return await purge_expired(db, storage)

    rooms_deleted, _ = run(expire_and_purge())

    assert rooms_deleted == 1
    items = client.get("/api/v1/rooms/keep/items", headers=auth(keep)).json()
    assert [i["file"]["name"] for i in items] == ["stays.txt"]
    assert len([p for p in storage.root.rglob("*") if p.is_file()]) == 1
