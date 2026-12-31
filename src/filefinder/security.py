"""Protects the local server from other websites and programs.

Listening on 127.0.0.1 keeps other computers out, but a website open in the
user's browser can still try to send requests to it. Three checks stop that:

1. Host: must be our exact address. Blocks "DNS rebinding" tricks.
2. Origin: if the browser sends one, it must be ours.
3. Token: every API call needs a random secret created at each launch.
"""

import secrets

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

TOKEN_HEADER = "x-filefinder-token"  # noqa: S105 - the header's name, not a secret

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
        "font-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; "
        "frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cache-Control": "no-store",
}


def new_token() -> str:
    """Create a fresh secret for one launch of the app."""
    return secrets.token_urlsafe(32)


class LocalOnlyMiddleware:
    """Rejects requests that did not come from FileFinder's own window."""

    def __init__(self, app: ASGIApp, *, token: str, host: str) -> None:
        self.app = app
        self._token = token.encode()
        self._host = host
        self._origin = f"http://{host}"

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            await self.app(scope, receive, send)
            return
        if scope["type"] != "http":
            # FileFinder does not use WebSockets, so refuse them outright.
            await send({"type": "websocket.close", "code": 1008})
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in SECURITY_HEADERS.items():
                    headers[name] = value
            await send(message)

        problem = self._find_problem(scope["path"], Headers(scope=scope))
        if problem is None:
            await self.app(scope, receive, send_with_headers)
            return
        status, message = problem
        await JSONResponse({"detail": message}, status_code=status)(
            scope, receive, send_with_headers
        )

    def _find_problem(self, path: str, headers: Headers) -> tuple[int, str] | None:
        if headers.getlist("host") != [self._host]:
            return 403, "Unexpected host"
        if any(origin != self._origin for origin in headers.getlist("origin")):
            return 403, "Requests from other websites are not allowed"
        if path == "/api" or path.startswith("/api/"):
            supplied = headers.get(TOKEN_HEADER, "").encode()
            if not secrets.compare_digest(supplied, self._token):
                return 401, "Missing or wrong token"
        return None
