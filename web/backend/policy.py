"""Same-origin API and bounded request bodies for the web client."""

import os

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse

from .core import DEMO


class WebPolicy:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = Headers(scope=scope)
        path = scope["path"]

        async def respond(message):
            if message["type"] == "http.response.start":
                h = MutableHeaders(scope=message)
                h["Content-Security-Policy"] = (
                    "default-src 'self'; img-src 'self' data: blob:; "
                    "frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'"
                )
                h["Referrer-Policy"] = "no-referrer"
                h["X-Content-Type-Options"] = "nosniff"
                h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
                if path.startswith("/api/"):
                    h["Cache-Control"] = "no-store"
            await send(message)

        async def deny(code, detail):
            await JSONResponse({"detail": detail}, status_code=code)(
                scope, receive, respond
            )

        hosts = os.getenv("PPA_LAN_HOSTS")
        if hosts:
            source = (scope.get("client") or ("",))[0]
            allowed = {host + ":8715" for host in hosts.split(",")}
            if headers.get("host", "") not in allowed or not (
                source == "127.0.0.1" or source.startswith("192.168.0.")
            ):
                return await deny(
                    403, "이 PC와 지정된 내부망에서만 접근할 수 있습니다."
                )
        if DEMO and (scope.get("client") or ("",))[0] not in (
            "127.0.0.1",
            "::1",
            "testclient",
        ):
            return await deny(403, "로컬 시연 전용입니다.")
        if scope["method"] not in {"GET", "HEAD"}:
            origin = headers.get("origin")
            if headers.get("x-ppadeon") != "web" or (
                origin and origin != scope["scheme"] + "://" + headers.get("host", "")
            ):
                return await deny(403, "허용되지 않은 요청입니다.")
            length = headers.get("content-length", "")
            if (
                not length.isdecimal()
                or len(length) > 10
                or "transfer-encoding" in headers
            ):
                return await deny(411, "요청 크기를 확인할 수 없습니다.")
            limit = 12_100_000 if path.rstrip("/") == "/api/upload" else 64_000
            if int(length) > limit:
                return await deny(413, "전송 용량을 초과했습니다.")
        await self.app(scope, receive, respond)
