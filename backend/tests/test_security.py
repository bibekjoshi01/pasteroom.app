import time
import uuid

from app.core.security import create_room_token, hash_password, read_room_token, verify_password


def test_password_hash_round_trip() -> None:
    stored = hash_password("secret1")

    assert "secret1" not in stored
    assert verify_password("secret1", stored)
    assert not verify_password("secret2", stored)


def test_same_password_hashes_differently_each_time() -> None:
    # Random salt: identical passwords don't produce identical hashes.
    assert hash_password("secret1") != hash_password("secret1")


def test_garbage_hash_never_verifies() -> None:
    assert not verify_password("x", "not-a-hash")


def test_token_round_trip() -> None:
    room_id = uuid.uuid4()
    granted = read_room_token(create_room_token(room_id, time.time() + 60, "m1", True))

    assert granted is not None
    assert (granted.room_id, granted.member_id, granted.is_owner) == (room_id, "m1", True)


def test_tampered_token_is_rejected() -> None:
    token = create_room_token(uuid.uuid4(), time.time() + 60, "m1", False)
    payload, signature = token.split(".")
    # E.g. a member trying to promote itself to owner.
    forged = create_room_token(uuid.uuid4(), time.time() + 60, "m1", True).split(".")[0]

    assert read_room_token(f"{forged}.{signature}") is None
    assert read_room_token(f"{payload}.{signature[:-2]}xx") is None
    assert read_room_token("garbage") is None


def test_expired_token_is_rejected() -> None:
    assert read_room_token(create_room_token(uuid.uuid4(), time.time() - 1, "m1", False)) is None
