"""Password hashing and room access tokens, using only the standard library.

Passwords: scrypt, a deliberately slow, memory-hard hash. We store only the hash
and a random salt, never the password, so a database leak doesn't reveal them.

Tokens: after someone creates or joins a room (with the password, if it has
one) they get a random token. It means nothing by itself: the server looks up
its hash in room_members to learn the room, the member and whether it's the
owner. So there is no key that could mint tokens if it leaked, and a token can
be revoked (Leave Room) by marking its member row.
"""

import base64
import hashlib
import hmac
import secrets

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


def new_member_id() -> str:
    return secrets.token_hex(16)


def new_room_token() -> str:
    """256 random bits, URL-safe. Unguessable, so no slow hash is needed to store it."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """What the database keeps instead of the token itself."""
    return hashlib.sha256(token.encode()).hexdigest()
