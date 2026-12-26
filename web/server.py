"""Web entry point for uvicorn server:app."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from backend import (
    accounts,
    auth,
    chatbot,
    cloud,
    media,
    projects,
    report,
    social,
    storage,
)
from backend.core import ROOT, init, require
from backend.media_trace import MediaTraceMiddleware
from backend.policy import WebPolicy

if cloud.postgres():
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


@app.exception_handler(Exception)
async def unexpected_request_error(request: Request, exc: Exception):
    trace = getattr(request.state, "media_trace", None)
    headers = {"X-Request-ID": trace.request_id} if trace else None
    return PlainTextResponse("Internal Server Error", status_code=500, headers=headers)


for module in (auth, accounts, chatbot, media, projects, social):
    app.include_router(module.router)


@app.get("/api/health")
def health():
    return {"ok": True, "cloud": cloud.CLOUD, "demoPostgres": cloud.DEMO_POSTGRES}


def local_routes():
    app.include_router(report.router)

    @app.get("/{route}")
    def page(route: str):
        require(
            route
            in [
                "brand",
                "studio",
                "admin",
                "chat_viewer",
                "members",
                "audit",
                "explore",
                "projects",
                "saved",
                "login",
                "business",
                "company",
                "email",
                "signup",
                "guide",
                "profile",
            ],
            code=404,
        )
        return FileResponse(ROOT / "build24/index.html")

    app.mount("/", StaticFiles(directory=ROOT / "build24", html=True, check_dir=False))


if not cloud.CLOUD:
    local_routes()
