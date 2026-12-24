"""Web entry point for uvicorn server:app."""

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend import accounts, auth, media, projects, report, social
from backend.core import ROOT, init, require
from backend.policy import WebPolicy

init()
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(WebPolicy)


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    return JSONResponse(
        {"detail": "입력 형식과 필수 항목을 확인해 주세요."}, status_code=422
    )


for module in (auth, accounts, media, projects, social, report):
    app.include_router(module.router)


@app.get("/{route}")
def page(route: str):
    require(
        route
        in [
            "brand",
            "studio",
            "admin",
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
