"""Password hashing and room access tokens, using only the standard library.

Passwords: scrypt, a deliberately slow, memory-hard hash. We store only the hash
and a random salt, never the password, so a database leak doesn't reveal them.

Tokens: after someone creates or joins a room (with the password, if it has
one) they get a token proving it. It also carries a random member id for that
device and whether it created the room, which decides what it may delete.
It's signed with SECRET_KEY using HMAC, so the server can verify it without
storing sessions, and nobody can forge or alter one (e.g. to claim ownership).
"""

import base64
import hashlib
import hmac
import json
import secrets
import time
import uuid
from dataclasses import dataclass

from app.core.config import get_settings

_SCRYPT_N, _SCRYPT_R, _SCRYPT_P = 2**14, 8, 1


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P)
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${_b64(salt)}${_b64(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt, digest = stored.split("$")
        if scheme != "scrypt":
            return False
        candidate = hashlib.scrypt(
            password.encode(), salt=_unb64(salt), n=int(n), r=int(r), p=int(p)
        )
    except (ValueError, TypeError):
        return False
    # Constant-time comparison: timing must not reveal how many bytes matched.
    return hmac.compare_digest(candidate, _unb64(digest))


def _sign(payload: str) -> str:
    key = get_settings().secret_key.encode()
    return _b64(hmac.new(key, payload.encode(), hashlib.sha256).digest())


@dataclass(frozen=True)
class RoomPass:
    """What a valid token proves: access to a room, as a given member."""

    room_id: uuid.UUID
    member_id: str
    is_owner: bool


def new_member_id() -> str:
    return secrets.token_hex(16)


def create_room_token(room_id: uuid.UUID, expires_at_ts: float, member_id: str, is_owner: bool) -> str:
    claims = {"r": str(room_id), "e": int(expires_at_ts), "m": member_id, "o": is_owner}
    payload = _b64(json.dumps(claims).encode())
    return f"{payload}.{_sign(payload)}"


def read_room_token(token: str) -> RoomPass | None:
    """What the token grants, or None if it's invalid or expired."""
    try:
        payload, signature = token.split(".")
        if not hmac.compare_digest(signature, _sign(payload)):
            return None
        data = json.loads(_unb64(payload))
        if data["e"] < time.time():
            return None
        return RoomPass(uuid.UUID(data["r"]), str(data["m"]), data["o"] is True)
    except (ValueError, KeyError, TypeError, AttributeError):
        return None
