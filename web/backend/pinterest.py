"""Read-only Pinterest board access for the current brand session."""

import hashlib
import os
import re
import secrets
import time
from urllib.parse import urlencode, urlsplit

import httpx
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, HTTPException, Path, Query, Request
from pydantic import BaseModel, Field

from . import cloud
from .core import me, require, session_id, transaction, write_transaction

router = APIRouter(prefix="/api/pinterest")
API = "https://api.pinterest.com/v5"
SCOPES = "boards:read,pins:read"
RECONNECT = "Pinterest 계정을 다시 연결해 주세요."
UNAVAILABLE = "Pinterest의 응답을 확인하지 못했어요. 잠시 후 다시 시도해 주세요."


class Authorization(BaseModel):
    state: str = Field(max_length=128)
    code: str = Field(default="", max_length=4096)


def settings(request):
    names = ("CLIENT_ID", "CLIENT_SECRET", "REDIRECT_URI", "TOKEN_KEY")
    client, secret, redirect, key = (os.getenv("PPA_PINTEREST_" + n, "").strip() for n in names)
    if not all((client, secret, redirect, key)):
        return None
    try:
        uri = urlsplit(redirect)
        origin = cloud.ORIGIN if cloud.CLOUD else str(request.base_url).rstrip("/")
        if (
            redirect != origin + "/brand" or uri.username or uri.password
            or not (uri.scheme == "https" or
                    (uri.scheme == "http" and uri.hostname in ("127.0.0.1", "localhost")))
        ):
            return None
        return client, secret, redirect, Fernet(key.encode())
    except ValueError:
        return None


def brand_session(request, db):
    user = me(request, db)
    require(user and user["role"] == "brand" and user["active"], "브랜드 계정으로 로그인해 주세요.")
    return session_id(request)


def state_digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def pinterest_json(method, path, **kwargs):
    try:
        with httpx.Client(timeout=8, follow_redirects=False) as client:
            response = client.request(method, API + path, **kwargs)
            if response.status_code in (401, 403):
                raise HTTPException(response.status_code, RECONNECT if response.status_code == 401 else
                                    "이 Pinterest 기능에 접근할 권한이 없어요.")
            if response.status_code == 404:
                raise HTTPException(404, "Pinterest에서 이 보드를 찾을 수 없어요.")
            if response.status_code == 429:
                raise HTTPException(429, "Pinterest 요청이 많아요. 잠시 후 다시 시도해 주세요.")
            response.raise_for_status()
            data = response.json()
            if isinstance(data, dict):
                return data
    except (httpx.HTTPError, ValueError):
        pass
    raise HTTPException(502, UNAVAILABLE)


@router.get("/status")
def status(request: Request):
    config = settings(request)
    with transaction() as db:
        session = brand_session(request, db)
        connected = config and db.execute(
            "SELECT 1 FROM pinterest_sessions WHERE session_token=? AND access_token IS NOT NULL AND expires>?",
            (session, time.time()),
        ).fetchone()
    return {"available": bool(config), "connected": bool(connected)}


@router.post("/connect")
def connect(request: Request):
    config = settings(request)
    require(config, "Pinterest 연결이 아직 설정되지 않았어요.", 503)
    client, _, redirect, _ = config
    state = "ppa-pinterest-" + secrets.token_urlsafe(32)
    with write_transaction(request) as db:
        session = brand_session(request, db)
        db.execute(
            """INSERT INTO pinterest_sessions(session_token,state,expires,access_token)
               VALUES(?,?,?,NULL) ON CONFLICT(session_token) DO UPDATE
               SET state=excluded.state, expires=excluded.expires, access_token=NULL""",
            (session, state_digest(state), time.time() + 600),
        )
    params = dict(client_id=client, redirect_uri=redirect, response_type="code", scope=SCOPES, state=state)
    return {"url": "https://www.pinterest.com/oauth/?" + urlencode(params)}


@router.post("/complete")
def complete(body: Authorization, request: Request):
    config = settings(request)
    require(config, "Pinterest 연결이 아직 설정되지 않았어요.", 503)
    client, secret, redirect, cipher = config
    claim = secrets.token_urlsafe(32)
    with write_transaction(request) as db:
        session = brand_session(request, db)
        pending = db.execute(
            """UPDATE pinterest_sessions SET state=?
               WHERE session_token=? AND state=? AND expires>? AND access_token IS NULL
               RETURNING session_token""",
            (claim, session, state_digest(body.state), time.time()),
        ).fetchone()
        require(pending, "Pinterest 연결 요청이 만료되었어요. 다시 시작해 주세요.", 400)
    if not body.code:
        return {"connected": False}
    data = pinterest_json("POST", "/oauth/token", auth=(client, secret), data={
        "grant_type": "authorization_code", "code": body.code, "redirect_uri": redirect,
    })
    access_token, expires_in = data.get("access_token"), data.get("expires_in")
    require(isinstance(access_token, str) and access_token and type(expires_in) is int and expires_in > 0,
            UNAVAILABLE, 502)
    with write_transaction(request) as db:
        session = brand_session(request, db)
        saved = db.execute(
            """UPDATE pinterest_sessions SET access_token=?, expires=?
               WHERE session_token=? AND state=? AND expires>? RETURNING session_token""",
            (cipher.encrypt(access_token.encode()).decode(), time.time() + expires_in, session, claim, time.time()),
        ).fetchone()
        require(saved, "Pinterest 연결 요청이 만료되었어요. 다시 시작해 주세요.", 409)
    return {"connected": True}


@router.post("/disconnect")
def disconnect(request: Request):
    with write_transaction(request) as db:
        session = brand_session(request, db)
        db.execute("DELETE FROM pinterest_sessions WHERE session_token=?", (session,))
    return {"connected": False}


def pinterest_headers(request):
    config = settings(request)
    with transaction() as db:
        session = brand_session(request, db)
        require(config, "Pinterest 연결이 아직 설정되지 않았어요.", 503)
        linked = db.execute(
            "SELECT access_token FROM pinterest_sessions WHERE session_token=? AND expires>? AND access_token IS NOT NULL",
            (session, time.time()),
        ).fetchone()
    require(linked, RECONNECT, 401)
    try:
        token = config[3].decrypt(linked["access_token"].encode()).decode()
    except InvalidToken:
        raise HTTPException(401, RECONNECT) from None
    return {"Authorization": f"Bearer {token}"}


def get_page(path, headers, cursor, **params):
    if cursor:
        params["bookmark"] = cursor
    page = pinterest_json("GET", path, headers=headers, params={"page_size": 24, **params})
    items = page.get("items")
    require(isinstance(items, list), UNAVAILABLE, 502)
    bookmark = page.get("bookmark")
    return (item for item in items if isinstance(item, dict)), bookmark if isinstance(bookmark, str) else None


@router.get("/boards")
def boards(request: Request, cursor: str = Query("", max_length=2048)):
    items, bookmark = get_page("/boards", pinterest_headers(request), cursor, privacy="PUBLIC")
    return {
        "items": [
            {"id": item["id"], "name": item.get("name") or "이름 없는 보드"}
            for item in items if str(item.get("privacy")).upper() == "PUBLIC"
            and re.fullmatch(r"[0-9]{1,32}", str(item.get("id", "")))
        ],
        "cursor": bookmark,
    }


def thumbnail(pin):
    media = pin.get("media")
    images = media.get("images") if isinstance(media, dict) else None
    if not isinstance(images, dict):
        return None
    for size in dict.fromkeys(("400x300", "600x", "150x150", *images)):
        entry = images.get(size)
        url = entry.get("url") if isinstance(entry, dict) else None
        if isinstance(url, str) and url.startswith("https://i.pinimg.com/"):
            return url
    return None


@router.get("/boards/{board_id}/pins")
def pins(request: Request, board_id: str = Path(pattern=r"^[0-9]{1,32}$"),
         cursor: str = Query("", max_length=2048)):
    headers = pinterest_headers(request)
    path = f"/boards/{board_id}"
    board = pinterest_json("GET", path, headers=headers)
    require(str(board.get("privacy")).upper() == "PUBLIC", "공개 보드만 볼 수 있어요.", 403)
    items, bookmark = get_page(path + "/pins", headers, cursor)
    return {
        "items": [
            {"id": item["id"], "title": item.get("title") or "Pinterest 핀",
             "image": thumbnail(item), "link": f"https://www.pinterest.com/pin/{item['id']}/"}
            for item in items if re.fullmatch(r"[0-9]{1,32}", str(item.get("id", "")))
        ],
        "cursor": bookmark,
    }
