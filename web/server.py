"""Web entry point for uvicorn server:app."""

from html import escape
import os

from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from backend import (
    accounts,
    board,
    auth,
    chatbot,
    cloud,
    deliveries,
    media,
    messages,
    projects,
    questions,
    recovery,
    report,
    social,
    storage,
)
from backend.core import DEMO, ROOT, init, require
from backend.media_trace import MediaTraceMiddleware
from backend.policy import WebPolicy

if cloud.remote_storage():
    storage.check_bucket()
init()
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(WebPolicy)
app.add_middleware(MediaTraceMiddleware)


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    return JSONResponse(
        {"detail": "입력 형식과 필수 항목을 확인해 주세요."}, status_code=422
    )


@app.exception_handler(HTTPException)
async def handle_http_error(request, exc):
    trace = getattr(request.state, "media_trace", None)
    if (
        trace is None or trace.operation != "approved_zip" or trace.project_id is None
        or request.headers.get("sec-fetch-mode") != "navigate"
        or "text/html" not in request.headers.get("accept", "")
    ):
        return await http_exception_handler(request, exc)
    project = trace.project_id
    detail = escape(str(exc.detail))
    return HTMLResponse(
        f"""<!doctype html>
<html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>승인본 다운로드 오류</title>
<main>
  <h1>승인본을 다운로드하지 못했습니다.</h1>
  <p>{detail}</p>
  <p>요청 ID <code>{trace.request_id}</code></p>
  <p><a href="/api/jobs/{project}/approved-photos.zip">다시 다운로드</a></p>
  <p><a href="/brand#{project}">촬영 관리로 돌아가기</a></p>
</main></html>""",
        status_code=exc.status_code,
        headers=exc.headers,
    )


@app.exception_handler(Exception)
async def unexpected_request_error(request: Request, exc: Exception):
    trace = getattr(request.state, "media_trace", None)
    headers = {"X-Request-ID": trace.request_id} if trace else None
    return PlainTextResponse("Internal Server Error", status_code=500, headers=headers)


for module in (auth, recovery, accounts, board, chatbot, deliveries, media, messages, projects, questions, social):
    app.include_router(module.router)


@app.get("/api/health")
def health():
    result = {"ok": True, "cloud": cloud.CLOUD, "demoPostgres": cloud.DEMO_POSTGRES}
    if cloud.LOCAL_POSTGRES or cloud.AWS:
        with cloud.transaction(read_only=True) as db:
            db.execute("SELECT id FROM users LIMIT 0")
        result.update(database="postgresql", storage="s3" if cloud.AWS else "local")
    return result


if cloud.AWS:
    @app.get("/photos/samples/{filename}")
    def sample_photo(filename: str):
        from fastapi import Response
        from backend.aws_store import release_key, store
        raw = store().read(release_key("samples/" + filename), "image/webp")
        return Response(raw, media_type="image/webp", headers={"Cache-Control": "public, max-age=3600"})


def local_routes():
    static = ROOT / ("build/zip-preview" if DEMO and os.getenv("PPA_ZIP_PREVIEW") == "1" else "build24")
    app.include_router(report.router)

    @app.api_route("/", methods=["GET", "HEAD"])
    def home():
        return FileResponse(static / "index.html", headers={"Cache-Control": "no-store"})

    @app.api_route("/{route}", methods=["GET", "HEAD"])
    def page(route: str):
        require(
            route
            in [
                "brand",
                "studio",
                "admin",
                "chat_viewer",
                "members",
                "reviews",
                "audit",
                "explore",
                "studios",
                "product",
                "projects",
                "requests",
                "board",
                "membership",
                "freelance",
                "freelance-register",
                "creators",
                "applications",
                "saved",
                "login",
                "business",
                "company",
                "email",
                "signup",
                "guide",
                "profile",
                "studio-tools",
            ],
            code=404,
        )
        return home()

    app.mount("/", StaticFiles(directory=static, html=True, check_dir=False))


if not cloud.CLOUD:
    local_routes()
