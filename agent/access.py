"""Shared dealership authentication at the ASGI boundary, including mounted files."""
import base64
import binascii
import hmac
import os

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class AdvisorAccess:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope["path"]
        if path in {"/", "/health", "/favicon.ico"} or path.startswith("/product-assets/"):
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        username = os.getenv("ADVISOR_USERNAME", "")
        password = os.getenv("ADVISOR_PASSWORD", "")
        scheme, _, token = headers.get("authorization", "").partition(" ")
        try:
            supplied = base64.b64decode(token, validate=True) if scheme.lower() == "basic" else b""
        except (ValueError, binascii.Error):
            supplied = b""
        configured = username and password and ":" not in username
        if not configured or not hmac.compare_digest(supplied, f"{username}:{password}".encode()):
            response = JSONResponse({"detail": "Advisor credentials required"}, status_code=401,
                                    headers={"WWW-Authenticate": 'Basic realm="Trackaroo", charset="UTF-8"',
                                             "Cache-Control": "no-store"})
            await response(scope, receive, send)
            return
        if scope["method"] not in {"GET", "HEAD", "OPTIONS"} and headers.get("sec-fetch-site") == "cross-site":
            await JSONResponse({"detail": "Cross-site update refused"}, status_code=403)(scope, receive, send)
            return

        async def private_send(message: Message) -> None:
            if message["type"] == "http.response.start":
                response_headers = MutableHeaders(scope=message)
                response_headers["Cache-Control"] = "private, no-store"
                response_headers["X-Frame-Options"] = "DENY"
                response_headers.add_vary_header("Authorization")
            await send(message)

        await self.app(scope, receive, private_send)
