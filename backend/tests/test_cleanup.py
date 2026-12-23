"""The cleanup job: batches, time budget, chunked orphan checks and failure tracking."""

import asyncio
import uuid
from collections.abc import Iterator
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.time import utcnow
from app.models.item import Item
from app.services import cleanup
from app.services.cleanup import CleanupStatus, Purged, _known, purge_expired, run_cleanup_forever, sweep_orphans
from app.storage import LocalStorage
from tests.conftest import TestSession, run, test_engine


@pytest.fixture(autouse=True)
def fresh_status() -> Iterator[None]:
    cleanup.status = CleanupStatus()
    yield
    cleanup.status = CleanupStatus()


async def _seed(rooms: int, items_per_room: int, *, expired: bool, storage: LocalStorage | None = None) -> list[uuid.UUID]:
    """Insert rooms full of file items straight into the database (fast, no rate limits)."""
    when = "now() - interval '1 minute'" if expired else "now() + interval '1 hour'"
    room_ids = [uuid.uuid4() for _ in range(rooms)]
    async with test_engine.begin() as conn:
        for room_id in room_ids:
            await conn.execute(
                text(f"INSERT INTO rooms (id, code, name, created_at, expires_at) VALUES (:id, :code, 'Bulk', now(), {when})"),
                {"id": room_id, "code": room_id.hex[:10]},
            )
            result = await conn.execute(
                text(
                    "INSERT INTO items (id, room_id, kind, sender, file_name, file_size, content_type, created_at, expires_at) "
                    f"SELECT gen_random_uuid(), :room, 'file', 'Bot', 'f.bin', 1, 'application/octet-stream', now(), {when} "
                    "FROM generate_series(1, :n) RETURNING id"
                ),
                {"room": room_id, "n": items_per_room},
            )
            if storage is not None:
                folder = storage.root / str(room_id)
                folder.mkdir()
                for (item_id,) in result:
                    (folder / str(item_id)).write_bytes(b"x")
    return room_ids


async def _count(table: str) -> int:
    async with test_engine.connect() as conn:
        return (await conn.execute(text(f"SELECT count(*) FROM {table}"))).scalar_one()


async def _purge(storage: LocalStorage, **kwargs) -> Purged:
    async with TestSession() as db:
        return await purge_expired(db, storage, **kwargs)


# ---------- batches and budget ----------


def test_a_backlog_bigger_than_one_batch_is_fully_deleted(storage: LocalStorage) -> None:
    async def scenario() -> Purged:
        await _seed(rooms=7, items_per_room=6, expired=True, storage=storage)
        await _seed(rooms=2, items_per_room=3, expired=False, storage=storage)
        return await _purge(storage, batch_size=5)

    purged = run(scenario())

    assert purged == Purged(rooms=7, items=42, finished=True)
    assert run(_count("rooms")) == 2 and run(_count("items")) == 6
    assert len(list(storage.root.iterdir())) == 2  # expired rooms' folders gone, live ones kept
    assert len([p for p in storage.root.rglob("*") if p.is_file()]) == 6


def test_a_run_stops_at_its_time_budget_and_the_next_run_continues(storage: LocalStorage) -> None:
    run(_seed(rooms=3, items_per_room=4, expired=True))

    first = run(_purge(storage, batch_size=5, budget_seconds=0))  # one batch, then out of time
    assert first == Purged(rooms=0, items=5, finished=False)
    assert run(_count("items")) == 7

    rest = run(_purge(storage, batch_size=5))
    assert rest.finished and rest.items == 7 and rest.rooms == 3
    assert run(_count("rooms")) == 0


def test_cleanup_statements_run_with_timeouts() -> None:
    async def settings_inside_a_batch() -> tuple[str, str]:
        async with TestSession() as db:
            assert await cleanup._begin_guarded(db, cleanup._CLEANUP_LOCK_ID)
            values = (
                (await db.execute(text("SHOW statement_timeout"))).scalar_one(),
                (await db.execute(text("SHOW lock_timeout"))).scalar_one(),
            )
            await db.rollback()
            # SET LOCAL ends with the transaction: the pooled connection is clean again.
            after = (await db.execute(text("SHOW statement_timeout"))).scalar_one()
            assert after == "0"
            return values

    assert run(settings_inside_a_batch()) == (cleanup.STATEMENT_TIMEOUT, cleanup.LOCK_TIMEOUT)


# ---------- orphans ----------


def test_existence_checks_handle_more_ids_than_postgres_allows_in_one_query() -> None:
    async def check() -> set[uuid.UUID]:
        room_ids = await _seed(rooms=1, items_per_room=2, expired=False)
        async with test_engine.connect() as conn:
            real = [row[0] for row in await conn.execute(text("SELECT id FROM items"))]
        ids = [uuid.uuid4() for _ in range(40_000)] + real  # one query would allow 32,767
        async with TestSession() as db:
            assert room_ids
            return await _known(db, Item.id, ids)

    assert len(run(check())) == 2


def test_only_one_process_sweeps_orphans_at_a_time(storage: LocalStorage) -> None:
    async def scenario():
        async with test_engine.connect() as other:
            await other.execute(text("SELECT pg_advisory_lock(:id)"), {"id": cleanup._ORPHAN_LOCK_ID})
            try:
                async with TestSession() as db:
                    return await sweep_orphans(db, storage)
            finally:
                await other.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": cleanup._ORPHAN_LOCK_ID})

    assert run(scenario()) is None


# ---------- failure tracking ----------


def test_status_goes_degraded_after_repeated_failures_and_recovers() -> None:
    job = CleanupStatus(interval=60, started_at=utcnow())
    assert job.state() == "starting"

    job.failed(RuntimeError("SELECT secret FROM somewhere"))
    job.failed(RuntimeError("again"))
    assert job.state() == "starting"  # one or two blips are not an alarm
    job.failed(RuntimeError("and again"))
    assert job.state() == "degraded"
    assert job.last_error == "RuntimeError"  # no message: it could hold SQL or paths

    job.succeeded(Purged(rooms=1, items=2, finished=True))
    assert job.state() == "ok" and job.consecutive_failures == 0 and job.last_error is None


def test_status_goes_degraded_when_no_run_succeeds_for_too_long() -> None:
    job = CleanupStatus(interval=60, started_at=utcnow())
    job.succeeded(Purged(0, 0, True))
    assert job.state() == "ok"
    assert job.state(now=utcnow() + timedelta(minutes=11)) == "degraded"
    assert CleanupStatus(interval=0).state() == "disabled"


def test_the_loop_survives_failures_and_counts_them(storage: LocalStorage) -> None:
    class BrokenSessions:
        def __call__(self):
            raise ConnectionError("database is down")

    async def scenario() -> None:
        task = asyncio.create_task(run_cleanup_forever(BrokenSessions(), storage, interval=0.01))
        await asyncio.sleep(0.2)
        assert not task.done()  # still looping
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    run(scenario())
    assert cleanup.status.consecutive_failures >= cleanup.ALERT_AFTER_FAILURES
    assert cleanup.status.state() == "degraded"


def test_the_loop_records_success(storage: LocalStorage) -> None:
    run(_seed(rooms=2, items_per_room=2, expired=True))

    async def scenario() -> None:
        task = asyncio.create_task(run_cleanup_forever(TestSession, storage, interval=0.05))
        for _ in range(100):
            await asyncio.sleep(0.02)
            if cleanup.status.last_success_at:
                break
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    run(scenario())
    assert cleanup.status.state() == "ok"
    assert (cleanup.status.rooms_deleted, cleanup.status.items_deleted) == (2, 4)


# ---------- endpoints ----------


def test_health_cleanup_reports_503_when_degraded_but_ready_stays_up(client: TestClient) -> None:
    cleanup.status = CleanupStatus(interval=60, started_at=utcnow())
    cleanup.status.succeeded(Purged(0, 0, True))
    ok = client.get("/health/cleanup")
    assert ok.status_code == 200 and ok.json()["status"] == "ok"

    for _ in range(cleanup.ALERT_AFTER_FAILURES):
        cleanup.status.failed(TimeoutError("statement timeout"))

    degraded = client.get("/health/cleanup")
    assert degraded.status_code == 503
    assert degraded.json()["status"] == "degraded"
    assert degraded.json()["consecutive_failures"] == cleanup.ALERT_AFTER_FAILURES
    assert degraded.json()["last_error"] == "TimeoutError"

    ready = client.get("/ready")
    assert ready.status_code == 200  # a failing cleanup doesn't take the server out of rotation
    assert ready.json()["cleanup"] == "degraded"
