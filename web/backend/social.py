"""Authorization code flow. No access tokens or email-based account merging."""

import hashlib
import os
import secrets
import time
from urllib.parse import urlencode, urlsplit

import httpx
from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse

from . import cloud
from .auth import issue, mark_local_signup
from .core import DEMO, check, public, require, string, transaction, tx

router = APIRouter(prefix="/api/social")
PROVIDERS = {
    "google": (
        "https://accounts.google.com/o/oauth2/v2/auth",
        "https://oauth2.googleapis.com/token",
        "https://openidconnect.googleapis.com/v1/userinfo",
    ),
    "kakao": (
        "https://kauth.kakao.com/oauth/authorize",
        "https://kauth.kakao.com/oauth/token",
        "https://kapi.kakao.com/v2/user/me",
    ),
    "naver": (
        "https://nid.naver.com/oauth2.0/authorize",
        "https://nid.naver.com/oauth2.0/token",
        "https://openapi.naver.com/v1/nid/me",
    ),
}
COOKIE = "__session" if cloud.CLOUD and not cloud.AWS else ("ppd_flow_demo" if DEMO else "ppd_flow")
BASE = os.getenv("PPA_PUBLIC_URL", "http://127.0.0.1:8715").rstrip("/")


def callback_base():
    # Private AWS relay checks POST Origin separately. Never trust a client-supplied Host.
    if cloud.AWS and os.getenv("PPA_SOCIAL_ORIGIN") == "https://ppadeon.com":
        return "https://ppadeon.com"
    return BASE


def credentials(provider):
    prefix = "PPA_" + provider.upper()
    return os.getenv(prefix + "_CLIENT_ID", "").strip(), os.getenv(
        prefix + "_CLIENT_SECRET", ""
    ).strip()


def enabled(provider):
    client, secret = credentials(provider)
    return bool(client and (secret or provider == "kakao"))


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def login_origin(request):
    if cloud.CLOUD:
        return callback_base()
    current = str(request.base_url).rstrip("/")
    if current == BASE:
        return BASE
    # The QA launcher validates and pins one private IPv4 address.
    host = os.getenv("PPA_LAN_HOSTS")
    if cloud.LOCAL_POSTGRES and host and current == f"https://{host}:8715":
        return f"https://{host}:8715"
    return None


def redirect(provider, origin):
    return origin + "/api/social/" + provider + "/callback"


def remember(res, token, origin):
    res.set_cookie(
        COOKIE,
        token,
        httponly=True,
        secure=origin.startswith("https:"),
        samesite="lax",
        max_age=600,
    )
    return res


@router.get("/providers")
def options():
    return {key: enabled(key) for key in PROVIDERS}


@router.get("/{provider}/start")
def start(provider: str, request: Request, role: str = "brand"):
    require(provider in PROVIDERS and role in ("brand", "studio"), code=404)
    if not enabled(provider):
        return RedirectResponse("/login?social=setup", 303)
    origin = login_origin(request)
    if not origin:
        return RedirectResponse("/login?social=origin", 303)
    if provider == "google" and origin != callback_base():
        return RedirectResponse("/login?social=google_lan", 303)
    parts = urlsplit(origin)
    require(parts.scheme == "https" or parts.hostname in ("localhost", "127.0.0.1"))
    if cloud.CLOUD:
        require(
            request.headers.get("sec-fetch-site", "same-origin")
            in ("same-origin", "none")
        )
    state = secrets.token_urlsafe(32)
    token = secrets.token_urlsafe(32)
    with transaction() as db:
        db.execute("DELETE FROM social_flows WHERE expires<=?", (time.time(),))
        db.execute(
            "INSERT INTO social_flows VALUES (?,?,?,?,?,?)",
            (digest(token), provider, state, role, None, time.time() + 600),
        )
    params = dict(
        client_id=credentials(provider)[0],
        redirect_uri=redirect(provider, origin),
        state=state,
        response_type="code",
    )
    if provider == "google":
        params["scope"] = "openid profile"
    return remember(
        RedirectResponse(PROVIDERS[provider][0] + "?" + urlencode(params), 303), token, origin
    )


def identity(provider, code, state, origin):
    client, secret = credentials(provider)
    payload = dict(
        client_id=client,
        code=code,
        grant_type="authorization_code",
        redirect_uri=redirect(provider, origin),
    )
    if secret:
        payload["client_secret"] = secret
    if provider == "naver":
        payload["state"] = state
    _, endpoint, profile = PROVIDERS[provider]
    with httpx.Client(timeout=8.0, follow_redirects=False) as http:
        result = http.post(endpoint, data=payload).raise_for_status().json()
        access = result["access_token"]
        data = (
            http.get(profile, headers={"Authorization": "Bearer " + access})
            .raise_for_status()
            .json()
        )
    if provider == "naver":
        data = data["response"]
    sub = data["sub" if provider == "google" else "id"]
    if type(sub) not in (str, int) or not 0 < len(str(sub)) <= 255:
        raise ValueError()
    return str(sub)


@router.get("/{provider}/callback")
def callback(provider: str, request: Request, state: str = "", code: str = ""):
    fail = RedirectResponse("/login?social=failed", 303)
    origin = login_origin(request)
    if not origin or provider not in PROVIDERS or not enabled(provider):
        return fail
    with transaction() as db:
        flow = db.execute(
            "DELETE FROM social_flows WHERE token=? AND provider=? AND state=? AND subject IS NULL AND expires>? RETURNING role",
            (digest(request.cookies.get(COOKIE, "")), provider, state, time.time()),
        ).fetchone()
    if not flow or not code:
        return fail
    try:
        sub = identity(provider, code, state, origin)
    except (httpx.HTTPError, TypeError, KeyError, ValueError):
        return fail
    with transaction() as db:
        user = db.execute(
            "SELECT u.id,u.role FROM social_accounts s JOIN users u ON s.uid=u.id WHERE provider=? AND subject=? AND u.role IN ('brand','studio')",
            (provider, sub),
        ).fetchone()
        if user:
            res = RedirectResponse("/" + user["role"], 303)
            if not cloud.CLOUD or cloud.AWS:
                res.delete_cookie(COOKIE)
            issue(db, res, request, user["id"])
            return res
        token = secrets.token_urlsafe(32)
        db.execute(
            "INSERT INTO social_flows VALUES (?,?,?,?,?,?)",
            (digest(token), provider, None, flow["role"], sub, time.time() + 600),
        )
        return remember(RedirectResponse("/signup?role=" + flow["role"], 303), token, origin)


@router.post("/complete")
def complete(b: dict, request: Request, res: Response, db=Depends(tx)):
    check(b.get("role") in ("brand", "studio", "member") and b.get("agree") is True)
    flow = db.execute(
        "DELETE FROM social_flows WHERE token=? AND subject IS NOT NULL AND expires>? RETURNING provider,subject",
        (digest(request.cookies.get(COOKIE, "")), time.time()),
    ).fetchone()
    require(flow, "인증이 만료되었습니다. 다시 로그인하세요.")
    check(
        not db.execute(
            "SELECT 1 FROM social_accounts WHERE provider=? AND subject=?",
            (flow["provider"], flow["subject"]),
        ).fetchone(),
        "이미 가입한 계정입니다. 다시 로그인하세요.",
    )
    uid = db.execute(
        "INSERT INTO users(name,role) VALUES(?,?) RETURNING id",
        (string(b, "name", 40), "brand" if b["role"] == "member" else b["role"]),
    ).fetchone()["id"]
    if b["role"] == "member":
        db.execute("UPDATE users SET profile=? WHERE id=?", ('{"onboarding":true}', uid))
    mark_local_signup(db, uid)
    db.execute(
        "INSERT INTO social_accounts VALUES(?,?,?)",
        (flow["provider"], flow["subject"], uid),
    )
    if not cloud.CLOUD or cloud.AWS:
        res.delete_cookie(COOKIE)
    issue(db, res, request, uid, joined=True)
    return public(db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone())
