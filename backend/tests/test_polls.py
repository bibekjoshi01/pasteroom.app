"""Polls and the "Only Admin Can Share" setting."""

import asyncio
import uuid
from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.models.poll import PollVote
from app.services import polls as poll_service
from app.api.deps import Member
from app.models.member import RoomMember
from app.models.room import Room
from tests.conftest import HOUR, TestSession, auth, run

API = "/api/v1/rooms"


def join(client: TestClient, session: dict) -> dict:
    response = client.post(f"{API}/{session['room']['code']}/join", json={})
    assert response.status_code == 200, response.text
    return response.json()


def url(session: dict, path: str = "") -> str:
    return f"{API}/{session['room']['code']}{path}"


def make_poll(client: TestClient, session: dict, **extra) -> dict:
    body = {"question": "Lunch?", "options": ["Pizza", "Sushi", "Tacos"], "sender": "Red Otter", **extra}
    response = client.post(url(session, "/polls"), json=body, headers=auth(session))
    assert response.status_code == 201, response.text
    return response.json()


def vote(client: TestClient, session: dict, poll: dict, *option_ids: str):
    return client.put(
        url(session, f"/polls/{poll['id']}/vote"), json={"option_ids": list(option_ids)}, headers=auth(session)
    )


def option(poll: dict, n: int) -> str:
    return poll["options"][n]["id"]


def share_text(client: TestClient, session: dict, text_: str = "hi"):
    return client.post(
        url(session, "/items/text"),
        json={"text": text_, "sender": "Red Otter", "expires_in": HOUR},
        headers=auth(session),
    )


# ---- Only Admin Can Share ---------------------------------------------------


def test_owner_only_sharing(client: TestClient, make_room: Callable[..., dict]) -> None:
    owner = make_room()
    guest = join(client, owner)
    assert client.get(url(guest, "/settings"), headers=auth(guest)).json() == {"owner_only": False, "is_owner": False}

    response = client.patch(url(owner, "/settings"), json={"owner_only": True}, headers=auth(owner))

    assert response.json() == {"owner_only": True, "is_owner": True}
    refused = share_text(client, guest)
    assert refused.status_code == 403
    assert "admin" in refused.json()["detail"]
    upload = client.post(
        url(guest, "/items/file"),
        files={"file": ("a.txt", b"x", "text/plain")},
        data={"sender": "Red Otter", "expires_in": str(HOUR)},
        headers=auth(guest),
    )
    assert upload.status_code == 403
    assert share_text(client, owner).status_code == 201  # the admin still can
    # Everyone can still read.
    assert len(client.get(url(guest, "/items"), headers=auth(guest)).json()) == 1

    client.patch(url(owner, "/settings"), json={"owner_only": False}, headers=auth(owner))
    assert share_text(client, guest).status_code == 201


def test_only_the_owner_changes_settings(client: TestClient, make_room: Callable[..., dict]) -> None:
    owner = make_room()
    guest = join(client, owner)

    response = client.patch(url(guest, "/settings"), json={"owner_only": True}, headers=auth(guest))

    assert response.status_code == 403
    assert client.get(url(owner, "/settings"), headers=auth(owner)).json()["owner_only"] is False


def test_repeating_a_setting_is_harmless(client: TestClient, make_room: Callable[..., dict]) -> None:
    owner = make_room()
    for _ in range(2):
        response = client.patch(url(owner, "/settings"), json={"owner_only": True}, headers=auth(owner))
        assert response.status_code == 200
        assert response.json()["owner_only"] is True


# ---- polls ----------------------------------------------------------------------


def test_create_and_list_poll(client: TestClient, make_room: Callable[..., dict]) -> None:
    owner = make_room()
    guest = join(client, owner)

    poll = make_poll(client, owner)

    assert [o["text"] for o in poll["options"]] == ["Pizza", "Sushi", "Tacos"]
    assert poll["closed"] is False and poll["voters"] == 0 and poll["my_votes"] == []
    assert poll["mine"] is True and poll["can_manage"] is True
    seen = client.get(url(guest, "/polls"), headers=auth(guest)).json()
    assert [p["id"] for p in seen] == [poll["id"]]
    assert seen[0]["mine"] is False and seen[0]["can_manage"] is False


def test_only_the_owner_creates_polls(client: TestClient, make_room: Callable[..., dict]) -> None:
    owner = make_room()
    guest = join(client, owner)

    response = client.post(
        url(guest, "/polls"), json={"question": "Q?", "options": ["A", "B"], "sender": "x"}, headers=auth(guest)
    )

    assert response.status_code == 403


def test_poll_input_is_checked(client: TestClient, make_room: Callable[..., dict]) -> None:
    owner = make_room()

    def create(**body) -> int:
        full = {"question": "Q?", "options": ["A", "B"], "sender": "x", **body}
        return client.post(url(owner, "/polls"), json=full, headers=auth(owner)).status_code

    assert create(options=["Only one"]) == 422
    assert create(options=[str(n) for n in range(11)]) == 422
    assert create(options=["Yes", " yes "]) == 422  # the same option twice
    assert create(options=["A", "   "]) == 422
    assert create(question="  ") == 422
    assert create(question="x" * 201) == 422
    assert create(options=["A", "x" * 81]) == 422
    assert create() == 201


def test_creating_twice_with_one_id_makes_one_poll(client: TestClient, make_room: Callable[..., dict]) -> None:
    owner = make_room()
    poll_id = str(uuid.uuid4())

    first = make_poll(client, owner, id=poll_id)
    again = make_poll(client, owner, id=poll_id)

    assert first["id"] == again["id"] == poll_id
    assert len(client.get(url(owner, "/polls"), headers=auth(owner)).json()) == 1


def test_a_poll_id_cant_be_taken_over(client: TestClient, make_room: Callable[..., dict]) -> None:
    room_a, room_b = make_room(), make_room()
    poll = make_poll(client, room_a)

    response = client.post(
        url(room_b, "/polls"),
        json={"id": poll["id"], "question": "Mine now?", "options": ["A", "B"], "sender": "x"},
        headers=auth(room_b),
    )

    assert response.status_code == 409


def test_vote_and_change_your_mind(client: TestClient, make_room: Callable[..., dict]) -> None:
    owner = make_room()
    guest = join(client, owner)
    poll = make_poll(client, owner)

    voted = vote(client, guest, poll, option(poll, 0)).json()
    assert voted["my_votes"] == [option(poll, 0)]
    assert [o["votes"] for o in voted["options"]] == [1, 0, 0]

    changed = vote(client, guest, poll, option(poll, 2)).json()
    assert changed["my_votes"] == [option(poll, 2)]
    assert [o["votes"] for o in changed["options"]] == [0, 0, 1]
    assert changed["voters"] == 1

    taken_back = vote(client, guest, poll).json()
    assert taken_back["my_votes"] == [] and taken_back["voters"] == 0


def test_voting_twice_counts_once(client: TestClient, make_room: Callable[..., dict]) -> None:
    owner = make_room()
    guest = join(client, owner)
    poll = make_poll(client, owner)

    vote(client, guest, poll, option(poll, 1))
    again = vote(client, guest, poll, option(poll, 1), option(poll, 1)).json()

    assert again["voters"] == 1
    assert [o["votes"] for o in again["options"]] == [0, 1, 0]


def test_single_choice_takes_one_answer(client: TestClient, make_room: Callable[..., dict]) -> None:
    owner = make_room()
    poll = make_poll(client, owner)

    response = vote(client, owner, poll, option(poll, 0), option(poll, 1))

    assert response.status_code == 422


def test_multiple_choice(client: TestClient, make_room: Callable[..., dict]) -> None:
    owner = make_room()
    guest = join(client, owner)
    poll = make_poll(client, owner, multiple=True)

    vote(client, owner, poll, option(poll, 0))
    result = vote(client, guest, poll, option(poll, 0), option(poll, 2)).json()

    assert result["voters"] == 2
    assert [o["votes"] for o in result["options"]] == [2, 0, 1]
    assert sorted(result["my_votes"]) == sorted([option(poll, 0), option(poll, 2)])


def test_cant_vote_for_another_polls_option(client: TestClient, make_room: Callable[..., dict]) -> None:
    owner = make_room()
    poll = make_poll(client, owner)
    other = make_poll(client, owner, question="Dinner?")

    assert vote(client, owner, poll, option(other, 0)).status_code == 422
    assert vote(client, owner, poll, str(uuid.uuid4())).status_code == 422


def test_results_hidden_until_you_vote(client: TestClient, make_room: Callable[..., dict]) -> None:
    owner = make_room()
    guest, other = join(client, owner), join(client, owner)
    poll = make_poll(client, owner)
    vote(client, other, poll, option(poll, 0))

    before = client.get(url(guest, "/polls"), headers=auth(guest)).json()[0]
    assert before["results_visible"] is False
    assert all(o["votes"] is None for o in before["options"])
    assert before["voters"] == 1  # how many voted is fine to know
    # The admin always sees them.
    assert client.get(url(owner, "/polls"), headers=auth(owner)).json()[0]["options"][0]["votes"] == 1

    after = vote(client, guest, poll, option(poll, 1)).json()
    assert after["results_visible"] is True
    assert [o["votes"] for o in after["options"]] == [1, 1, 0]


def test_close_poll(client: TestClient, make_room: Callable[..., dict]) -> None:
    owner = make_room()
    guest, other = join(client, owner), join(client, owner)
    poll = make_poll(client, owner)
    vote(client, guest, poll, option(poll, 0))

    assert client.post(url(guest, f"/polls/{poll['id']}/close"), headers=auth(guest)).status_code == 403
    closed = client.post(url(owner, f"/polls/{poll['id']}/close"), headers=auth(owner))
    assert closed.status_code == 200 and closed.json()["closed"] is True
    closed_at = closed.json()["closed_at"]

    # Closing again changes nothing.
    again = client.post(url(owner, f"/polls/{poll['id']}/close"), headers=auth(owner)).json()
    assert again["closed_at"] == closed_at
    # No more votes, not even changes.
    assert vote(client, other, poll, option(poll, 1)).status_code == 409
    assert vote(client, guest, poll).status_code == 409
    # Results are now visible to everyone, voter or not.
    seen = client.get(url(other, "/polls"), headers=auth(other)).json()[0]
    assert seen["results_visible"] is True
    assert [o["votes"] for o in seen["options"]] == [1, 0, 0]


def test_delete_poll(client: TestClient, make_room: Callable[..., dict]) -> None:
    owner = make_room()
    guest = join(client, owner)
    poll = make_poll(client, owner)
    vote(client, guest, poll, option(poll, 0))

    assert client.delete(url(guest, f"/polls/{poll['id']}"), headers=auth(guest)).status_code == 403
    assert client.delete(url(owner, f"/polls/{poll['id']}"), headers=auth(owner)).status_code == 204
    assert client.delete(url(owner, f"/polls/{poll['id']}"), headers=auth(owner)).status_code == 404
    assert client.get(url(guest, "/polls"), headers=auth(guest)).json() == []
    assert vote(client, guest, poll, option(poll, 0)).status_code == 404


def test_polls_are_room_scoped(client: TestClient, make_room: Callable[..., dict]) -> None:
    room_a, room_b = make_room(), make_room()
    poll = make_poll(client, room_a)

    assert vote(client, room_b, poll, option(poll, 0)).status_code == 404
    assert client.post(url(room_b, f"/polls/{poll['id']}/close"), headers=auth(room_b)).status_code == 404
    assert client.get(url(room_b, "/polls"), headers=auth(room_b)).json() == []


def test_polls_work_while_only_the_admin_can_share(client: TestClient, make_room: Callable[..., dict]) -> None:
    owner = make_room()
    guest = join(client, owner)
    client.patch(url(owner, "/settings"), json={"owner_only": True}, headers=auth(owner))
    poll = make_poll(client, owner)

    assert vote(client, guest, poll, option(poll, 0)).status_code == 200


def test_simultaneous_votes_leave_one_answer(client: TestClient, make_room: Callable[..., dict]) -> None:
    """The same member voting for different options at the same moment (two tabs)."""
    owner = make_room()
    poll = make_poll(client, owner)
    room_id, member_id = run(_owner_of(owner))

    async def race() -> None:
        async def one(option_id: str) -> None:
            # Each its own session and connection, like separate requests.
            async with TestSession() as db:
                member = Member(room=await db.get(Room, room_id), id=member_id, is_owner=True)
                await poll_service.vote(db, member, uuid.UUID(poll["id"]), [uuid.UUID(option_id)])

        await asyncio.gather(*(one(option(poll, n % 3)) for n in range(12)))

    run(race())

    async def count() -> int:
        async with TestSession() as db:
            return await db.scalar(select(func.count()).select_from(PollVote)) or 0

    assert run(count()) == 1


async def _owner_of(session: dict) -> tuple[uuid.UUID, str]:
    async with TestSession() as db:
        room = await db.scalar(select(Room).where(Room.code == session["room"]["code"]))
        owner = await db.scalar(select(RoomMember).where(RoomMember.room_id == room.id, RoomMember.is_owner))
        return room.id, owner.id
