"""Same-origin API and bounded request bodies for the web client."""

from ipaddress import ip_address, ip_network
import os
import re

from starlette.datastructures import Headers, MutableHeaders, QueryParams
from starlette.responses import JSONResponse

from . import cloud
from .core import DEMO, PORTFOLIO_BYTES, PROJECT_PHOTO_BYTES

ZIP_LIMIT = 128_000_000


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
                    "default-src 'self'; img-src 'self' data: blob: https://i.pinimg.com https://serpapi.com/searches/ "
                    "https://encrypted-tbn0.gstatic.com https://encrypted-tbn1.gstatic.com https://encrypted-tbn2.gstatic.com https://encrypted-tbn3.gstatic.com; "
                    "frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'"
                )
                h["Referrer-Policy"] = "no-referrer"
                h["X-Content-Type-Options"] = "nosniff"
                is_html = h.get("content-type", "").startswith("text/html")
                microphone = "(self)" if is_html else "()"
                h["Permissions-Policy"] = f"camera=(), microphone={microphone}, geolocation=()"
                if path.startswith("/api/") or (cloud.LOCAL_POSTGRES and is_html):
                    h["Cache-Control"] = "no-store"
            await send(message)

        async def deny(code, detail):
            await JSONResponse({"detail": detail}, status_code=code)(
                scope, receive, respond
            )

        if cloud.AWS:
            # Only the private reverse proxy can reach this port. It replaces this header.
            from .aws_store import admin_ips
            clients = headers.getlist("x-ppa-client")
            scope["aws_admin_allowed"] = len(clients) == 1 and clients[0] in admin_ips()
            if path.startswith("/api/admin/") and not scope["aws_admin_allowed"]:
                return await deny(403, "관리자 접근이 제한됩니다.")
            if path.startswith("/api/admin/qa-login/"):
                return await deny(404, "경로를 찾을 수 없습니다.")
        if cloud.CLOUD and not path.startswith("/api/") and not (
            cloud.AWS and path.startswith("/photos/samples/") and scope["method"] == "GET"
        ):
            return await deny(404, "경로를 찾을 수 없습니다.")
        hosts = os.getenv("PPA_LAN_HOSTS")
        if cloud.LOCAL_POSTGRES:
            source = (scope.get("client") or ("",))[0]
            host = headers.get("host", "")
            local = (
                host == "127.0.0.1:8715"
                and source == "127.0.0.1"
            )
            if not local and not (
                hosts
                and host == hosts + ":8715"
                and scope["scheme"] == "https"
                and ip_address(source) in ip_network(os.environ["PPA_LOCAL_NETWORK"])
            ):
                return await deny(403, "접근할 수 없습니다.")
            scope["qa_admin_allowed"] = (
                local or source == os.getenv("QA_ADMIN_IP")
            )

            if not local and path.startswith(
                ("/api/admin/qa-login", "/downloads/")
            ):
                return await deny(403, "서버 PC 전용입니다.")

            # /membership is the public onboarding page. Match entire admin segments.
            if not scope["qa_admin_allowed"] and (
                path.lstrip("/").partition("/")[0] in {"admin", "members", "reviews", "audit"}
                or path.startswith("/api/admin/")
            ):
                return await deny(403, "관리자 접근이 제한됩니다.")
        elif hosts:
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
                (cloud.CLOUD and origin != cloud.ORIGIN)
                or (
                    not cloud.CLOUD
                    and origin
                    and origin != scope["scheme"] + "://" + headers.get("host", "")
                )
            ):
                return await deny(403, "허용되지 않은 요청입니다.")
            route = path.rstrip("/")
            # A profile includes up to 100 paths, original filenames and cut labels.
            limit = 160_000 if route == "/api/profile" else 64_000
            if re.fullmatch(r"/api/jobs/[0-9]{1,15}/messages/image", route):
                limit = PROJECT_PHOTO_BYTES + 100_000
            if route == "/api/upload":
                job = QueryParams(scope.get("query_string", b"")).get("job", "0")
                limit = (PORTFOLIO_BYTES if job == "0" else PROJECT_PHOTO_BYTES) + 100_000
            if cloud.delivery_enabled() and re.fullmatch(r"/api/jobs/[0-9]{1,15}/deliveries/?", path):
                limit = ZIP_LIMIT
            length = headers.get("content-length", "")
            if length and (not length.isdecimal() or len(length) > 10):
                return await deny(411, "요청 크기를 확인할 수 없습니다.")
            if length and int(length) > limit:
                return await deny(413, "전송 용량을 초과했습니다.")
            if not length or "transfer-encoding" in headers:
                if not cloud.CLOUD or (cloud.AWS and limit == ZIP_LIMIT):
                    return await deny(411, "요청 크기를 확인할 수 없습니다.")
                # Hosting may forward a chunked request. Bound it before parsing.
                body = bytearray()
                while True:
                    event = await receive()
                    if event["type"] == "http.disconnect":
                        return
                    chunk = event.get("body", b"")
                    if len(body) + len(chunk) > limit:
                        return await deny(413, "전송 용량을 초과했습니다.")
                    body.extend(chunk)
                    if not event.get("more_body"):
                        break

                delivered = False

                async def replay():
                    nonlocal delivered
                    if delivered:
                        return await receive()
                    delivered = True
                    return {
                        "type": "http.request",
                        "body": bytes(body),
                        "more_body": False,
                    }

                return await self.app(scope, replay, respond)
        await self.app(scope, receive, respond)
