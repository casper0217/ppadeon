import hashlib
import hmac
import os
import secrets
import time
from typing import Literal

from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from . import cloud, demo_catalog
from .core import (
    COOKIE,
    aws_account_allowed,
    DEMO,
    check,
    decode,
    encode,
    locked,
    demo_viewer_password,
    hasher,
    me,
    public,
    require,
    session_id,
    transaction,
    tx,
)

router = APIRouter()
DUMMY = hasher.hash(secrets.token_urlsafe(24))


class Company(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=40)
    registration: str = Field(max_length=10, pattern=r"^([0-9]{10})?$")
    overseas: bool
    industry: Literal[
        "패션·의류",
        "뷰티·화장품",
        "식품·음료",
        "리빙·인테리어",
        "주얼리·잡화",
        "디지털·가전",
        "사진·영상 스튜디오",
        "광고·마케팅",
        "기타",
    ]
    size: Literal["1인", "2~9명", "10~49명", "50~99명", "100~299명", "300명 이상"]
    referrer: str = Field("", max_length=60)


class Login(BaseModel):
    company: Company | None = None
    model_config = ConfigDict(extra="forbid")
    mode: Literal["join", "login", "admin", "out", "demo", "demo_viewer"]
    email: str | None = Field(
        None, max_length=200, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    )
    password: str | None = Field(None, max_length=128)
    role: Literal["brand", "studio", "member"] | None = None
    name: str | None = Field(None, max_length=40)
    agree: bool = False
    id: int | None = Field(None, ge=1, le=max(demo_catalog.STUDIO_IDS))


class PasswordChange(BaseModel):
    current: str = Field(min_length=8, max_length=128)
    new: str = Field(min_length=12, max_length=128)


def verify(row, password):
    value = row["pw"] if row and row["pw"] else DUMMY
    if value.startswith("$argon2"):
        try:
            return hasher.verify(value, password) and row is not None
        except (VerificationError, InvalidHashError):
            return False
    # Existing v2.2 hashes used stripped input. Upgrade on successful login.
    legacy = hashlib.scrypt(
        password.strip().encode(), salt=row["salt"].encode(), n=2**14, r=8, p=1
    )
    return hmac.compare_digest(value, legacy.hex())


def throttle(req: Request, identity: str = "", *, maximum=15, recovery=False):
    client = req.client.host if req.client else "unknown"
    if recovery:
        client = "recovery:" + hashlib.sha256(identity.lower().encode()).hexdigest()
    elif (cloud.CLOUD or cloud.LOCAL_POSTGRES) and identity:
        # A shared reverse proxy is not a unique client.
        client = hashlib.sha256(identity.lower().encode()).hexdigest()
    now = time.time()
    with transaction() as db:
        if cloud.postgres():
            db.execute("SELECT pg_advisory_xact_lock(hashtext(?))", (client,))
        db.execute("DELETE FROM auth_attempts WHERE at<?", (now - 300,))
        attempts = db.execute(
            "SELECT count(*) AS total FROM auth_attempts WHERE client=?", (client,)
        ).fetchone()["total"]
        require(attempts < maximum, "잠시 후 다시 시도해 주세요." if recovery else "잠시 후 다시 로그인해 주세요.", 429)
        db.execute("INSERT INTO auth_attempts VALUES(?,?)", (client, now))


def limit(req: Request):
    throttle(req)


def issue(db, res, req, uid, *, joined=False, login=True):
    if cloud.AWS:
        account = db.execute("SELECT active,is_qa,role,email FROM users WHERE id=?", (uid,)).fetchone()
        require(aws_account_allowed(account, req), "이 환경에서 사용할 수 없는 계정입니다.")
    if login and not cloud.DEMO_POSTGRES:
        now = time.time()
        db.execute("UPDATE users SET login_at=?, joined_at=COALESCE(?,joined_at) WHERE id=?",
                   (now, now if joined else None, uid))
    token = secrets.token_urlsafe(32)
    db.execute(
        "DELETE FROM sessions WHERE token=? OR expires<=?",
        (session_id(req), time.time()),
    )
    db.execute(
        "INSERT INTO sessions VALUES(?,?,?)",
        (hashlib.sha256(token.encode()).hexdigest(), uid, time.time() + 43200),
    )
    res.set_cookie(
        COOKIE,
        token,
        httponly=True,
        samesite="strict",
        secure=cloud.CLOUD or req.url.scheme == "https",
        max_age=43200,
    )


def limit_login(req: Request, b: Login):
    if b.mode in ("login", "admin", "join", "demo_viewer"):
        throttle(req, b.email or "")
    return b


def mark_local_signup(db, uid):
    # Local QA users can work with the seeded studios. Never reclassify existing logins.
    if cloud.LOCAL_POSTGRES:
        db.execute("UPDATE users SET is_qa=1 WHERE id=? AND role IN ('brand','studio')", (uid,))


class Membership(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["brand", "freelancer", "business"]
    company: Company | None = None


def save_company(db, uid, c):
    check(c.overseas == (c.registration == ""), "사업자 등록번호를 확인해 주세요.")
    db.execute(
        "INSERT INTO companies VALUES(?,?,?,?,?,?,?)",
        (uid, c.name, c.registration or None, int(c.overseas), c.industry, c.size, c.referrer),
    )


@router.post("/api/membership")
def membership(b: Membership, u=Depends(me), db=Depends(tx)):
    require(u and u["active"] and u["role"] == "brand")
    row = db.execute(locked("SELECT * FROM users WHERE id=?"), (u["id"],)).fetchone()
    require(row["active"] and row["role"] == "brand" and decode(row["profile"]).get("onboarding"),
            "이미 회원 정보가 등록되어 있습니다.", 409)
    if b.kind == "business":
        check(b.company, "사업자 정보가 필요합니다.")
    if b.company:
        check(b.kind != "freelancer")
        save_company(db, row["id"], b.company)
    role = "brand" if b.kind == "brand" else "studio"
    member_type = "business" if b.company else b.kind
    db.execute("UPDATE users SET role=?,profile=? WHERE id=?",
               (role, encode({"memberType": member_type}), row["id"]))
    return {"role": role, "memberType": member_type}


@router.post("/api/auth")
def auth(res: Response, req: Request, b: Login = Depends(limit_login), db=Depends(tx)):
    if b.mode == "admin":
        require(
            cloud.admin_allowed(req),
            "관리자 로그인이 허용되지 않은 위치입니다."
        )
    if b.mode == "out":
        db.execute("DELETE FROM sessions WHERE token=?", (session_id(req),))
        res.delete_cookie(COOKIE)
        return
    if b.mode == "demo":
        require(DEMO and not cloud.postgres())
        # IDs 101-106 are reserved for password-protected chat viewers.
        role = "studio" if b.id in demo_catalog.STUDIO_IDS else {9: "brand", 10: "admin"}.get(b.id)
        require(role is not None)
        user = db.execute(
            """SELECT * FROM users WHERE id=? AND role=? AND email IS NULL
               AND NOT EXISTS(SELECT 1 FROM social_accounts WHERE uid=users.id)""",
            (b.id, role),
        ).fetchone()
        require(user)
    elif b.mode == "demo_viewer":
        require(DEMO and not cloud.CLOUD and os.getenv("PPA_DEMO") == "1")
        password = demo_viewer_password(b.id)
        require(
            password and hmac.compare_digest(password.encode(), (b.password or "").encode()),
            "열람 계정 또는 비밀번호를 확인해 주세요.",
        )
        user = db.execute(
            """SELECT users.* FROM users JOIN demo_chat_viewers ON uid=users.id
               WHERE users.id=? AND role='chat_viewer' AND active=1""",
            (b.id,),
        ).fetchone()
        require(user, "열람 권한이 없습니다.")
    else:
        check(
            b.email and b.password and len(b.password) >= 8,
            "이메일과 비밀번호를 확인해 주세요.",
        )
        email = b.email.lower()
        if b.mode == "join":
            check(b.agree and b.role and b.name and b.name.strip())
            check(b.role != "member" or not b.company)
            check(len(b.password.strip()) >= 12, "비밀번호는 12자 이상 입력해 주세요.")
            check(email != "admin@ppadeon.local")
            if cloud.LOCAL_POSTGRES or cloud.AWS:
                check(not email.endswith("@qa.ppadeon.example"),
                      "기본 테스트 계정 전용 주소입니다. 다른 이메일을 입력해 주세요.")
            created = db.execute(
                "INSERT INTO users(email,name,role,salt,pw) VALUES(?,?,?,'',?) ON CONFLICT(email) DO NOTHING RETURNING id",
                (
                    email,
                    "입점 준비 중"
                    if b.company and b.role == "studio"
                    else b.name.strip(),
                    "brand" if b.role == "member" else b.role,
                    hasher.hash(b.password),
                ),
            )
            new_user = created.fetchone()
            check(new_user, "해당 이메일로 가입할 수 없습니다.")
            mark_local_signup(db, new_user["id"])
            if b.role == "member":
                db.execute("UPDATE users SET profile=? WHERE id=?",
                           (encode({"onboarding": True}), new_user["id"]))
        user = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if b.mode == "join" and b.company:
            c = b.company
            check(
                c.name == b.name.strip() and (c.overseas == (c.registration == "")),
                "기업명과 사업자 등록번호를 확인해 주세요.",
            )
            save_company(db, user["id"], c)
        if b.mode != "join":
            require(
                verify(user, b.password)
                and (user["role"] == "admin") == (b.mode == "admin"),
                "로그인 정보 또는 접속 경로를 확인해 주세요.",
            )
            if not user["pw"].startswith("$argon2") or hasher.check_needs_rehash(
                user["pw"]
            ):
                db.execute(
                    "UPDATE users SET salt='',pw=? WHERE id=?",
                    (hasher.hash(b.password), user["id"]),
                )
    issue(db, res, req, user["id"], joined=b.mode == "join")
    return public(user)


@router.post("/api/password", dependencies=[Depends(limit)])
def change_password(
    b: PasswordChange, req: Request, res: Response, u=Depends(me), db=Depends(tx)
):
    require(u and u["pw"])
    require(verify(u, b.current), "현재 비밀번호를 확인해 주세요.")
    check(
        len(b.new.strip()) >= 12 and b.new != b.current,
        "다른 비밀번호를 12자 이상 입력해 주세요.",
    )
    db.execute(
        "UPDATE users SET pw=?,salt='' WHERE id=?", (hasher.hash(b.new), u["id"])
    )
    db.execute("DELETE FROM sessions WHERE uid=?", (u["id"],))
    issue(db, res, req, u["id"], login=False)
