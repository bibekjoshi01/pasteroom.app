"""ASGI middleware: request body limits and response headers.

Written as plain ASGI (not Starlette's BaseHTTPMiddleware) so request bodies
stream through untouched and nothing is buffered in memory.
"""

import json
import secrets
from collections.abc import Callable

from starlette.types import ASGIApp, Message, Receive, Scope, Send


def _json_response(status: int, detail: str) -> tuple[Message, Message]:
    body = json.dumps({"detail": detail}).encode()
    start: Message = {
        "type": "http.response.start",
        "status": status,
        "headers": [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode()),
            (b"connection", b"close"),
        ],
    }
    return start, {"type": "http.response.body", "body": body}


class BodySizeLimitMiddleware:
    """Rejects request bodies over a size limit with 413, as they arrive.

    Checking after the fact isn't enough: the multipart parser writes the whole
    upload to a temporary file before our route runs, so a client that sends
    no Content-Length (chunked) could otherwise stream gigabytes to disk.
    `limit_for(scope)` picks the limit per request (uploads get a bigger one).
    """

    def __init__(self, app: ASGIApp, limit_for: Callable[[Scope], int], message: Callable[[int], str]) -> None:
        self.app = app
        self.limit_for = limit_for
        self.message = message

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        limit = self.limit_for(scope)
        reject_start, reject_body = _json_response(413, self.message(limit))

        declared = dict(scope["headers"]).get(b"content-length")
        if declared is not None and declared.isdigit() and int(declared) > limit:
            await send(reject_start)
            await send(reject_body)
            return

        received = 0
        rejected = False
        response_started = False

        async def limited_receive() -> Message:
            nonlocal received, rejected
            if rejected:
                return {"type": "http.disconnect"}
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    rejected = True
                    if not response_started:
                        await send(reject_start)
                        await send(reject_body)
                    # The app sees the client "disconnect" and stops reading.
                    return {"type": "http.disconnect"}
            return message

        async def guarded_send(message: Message) -> None:
            nonlocal response_started
            if rejected:
                return  # we already answered 413; drop whatever the app tries to send
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, guarded_send)
        except Exception:
            if not rejected:
                raise
            # The app failed only because we cut its body short; the 413 stands.


class ResponseHeadersMiddleware:
    """Security and caching headers on every response, plus a request id.

    - Cache-Control: no-store. Room contents are private and short-lived; no
      browser or proxy cache should keep a copy after the room is deleted.
    - nosniff / frame / referrer headers: cheap hardening for an API that
      also serves user-uploaded files.
    - X-Request-ID: echoed back (or generated) and stored on request.state, so
      an error a user reports can be found in the logs.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming = dict(scope["headers"]).get(b"x-request-id", b"").decode("latin-1")
        request_id = incoming if 0 < len(incoming) <= 64 and incoming.isprintable() else secrets.token_hex(8)
        scope.setdefault("state", {})["request_id"] = request_id

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                present = {name.lower() for name, _ in headers}
                defaults = {
                    b"cache-control": b"no-store",
                    b"x-content-type-options": b"nosniff",
                    b"x-frame-options": b"DENY",
                    b"referrer-policy": b"no-referrer",
                    # The API is data, not pages: keep it (and shared files) out of search results.
                    b"x-robots-tag": b"noindex, nofollow",
                    b"x-request-id": request_id.encode("latin-1"),
                }
                headers += [(k, v) for k, v in defaults.items() if k not in present]
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_headers)
