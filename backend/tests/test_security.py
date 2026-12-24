from fastapi.testclient import TestClient

from app.core.security import hash_password, hash_token, new_room_token, verify_password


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


def test_tokens_are_random_and_stored_only_as_a_hash() -> None:
    a, b = new_room_token(), new_room_token()

    assert a != b and len(a) >= 43  # 256 random bits
    assert hash_token(a) == hash_token(a) and hash_token(a) != hash_token(b)
    assert a not in hash_token(a)


def test_browsers_may_call_every_route(client: TestClient) -> None:
    """A browser on another origin (local dev: web on :3000, API on :8000) asks
    first with a preflight; a method missing from the CORS settings fails there."""
    from app.core.config import get_settings
    from app.main import app

    origin = get_settings().cors_origins[0]
    # Every method of every route, as the API describes itself.
    methods = {m.upper() for ops in app.openapi()["paths"].values() for m in ops} - {"HEAD", "OPTIONS"}
    assert {"PUT", "PATCH"} <= methods  # the poll vote and the room settings
    for method in sorted(methods):
        response = client.options(
            "/api/v1/rooms/abcd/items",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": method,
                "Access-Control-Request-Headers": "authorization, content-type",
            },
        )
        assert response.status_code == 200, f"{method} preflight: {response.status_code}"
