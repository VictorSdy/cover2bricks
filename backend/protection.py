"""ASGI middleware for a service open to the internet.

Security headers, request size limit, and an optional per-client rate limit on the
conversion endpoints. The rate limit is held in memory, so it counts per worker.
"""

import time
from collections import Counter

from starlette.datastructures import Headers, MutableHeaders
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse

# blob: and data: are the previews and PDFs created by the page itself
CSP = "; ".join([
    "default-src 'self'",
    "img-src 'self' data: blob:",
    "connect-src 'self' blob:",
    "style-src 'self' 'unsafe-inline'",
    "object-src blob:",
    "frame-src blob:",
    "base-uri 'none'",
    "frame-ancestors 'none'",
])


class Protection:
    def __init__(self, app, max_body: int, per_minute: int = 0):
        self.app = app
        self.max_body = max_body
        self.per_minute = per_minute
        self.window = 0
        self.hits: Counter = Counter()

    def _over_limit(self, client: str) -> bool:
        window = int(time.monotonic() // 60)
        if window != self.window:
            self.window = window
            self.hits.clear()
        self.hits[client] += 1
        return self.hits[client] > self.per_minute

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Content-Type-Options"] = "nosniff"
                headers["Referrer-Policy"] = "no-referrer"
                if scope["path"] != "/docs":  # Swagger UI loads its files from a CDN
                    headers["Content-Security-Policy"] = CSP
            await send(message)

        def refuse(status, detail, **headers):
            response = JSONResponse({"detail": detail}, status, headers)
            return response(scope, receive, send_with_headers)

        if self.per_minute and scope["path"].startswith("/convert"):
            client = scope["client"][0] if scope.get("client") else ""
            if self._over_limit(client):
                return await refuse(429, "Too many requests", **{"Retry-After": "60"})

        length = Headers(scope=scope).get("content-length", "")
        if length.isdigit() and int(length) > self.max_body:
            return await refuse(413, "Request is too large")

        received = 0

        async def limited_receive():
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > self.max_body:
                raise HTTPException(413, "Request is too large")
            return message

        await self.app(scope, limited_receive, send_with_headers)
