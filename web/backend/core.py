import hashlib
import json
import os
import secrets
import sqlite3
import time
from contextlib import closing, contextmanager
from pathlib import Path

from argon2 import PasswordHasher
from fastapi import Depends, HTTPException, Request

from . import cloud, cuts, demo_catalog

hasher = PasswordHasher()
ROOT = Path(__file__).resolve().parent.parent
DATA = Path(
    os.getenv(
        "PPA_DATA",
        ROOT / ("data/demo-v24" if os.getenv("PPA_DEMO") == "1" else "data/private"),
    )
)
if cloud.CLOUD:
    cloud.validate()
else:
    DATA.mkdir(exist_ok=True, parents=True)
DEMO = os.getenv("PPA_DEMO") == "1"
# Service rates are stored separately from the final project quote.
# 컷 상품과 기본 단가. 1 SKU에 최대 MAX_CUTS컷까지 스튜디오가 정한다.
SPECIALTIES = cuts.NAMES
MAX_CUTS = 5
PORTFOLIO_BYTES = 20_000_000
PROJECT_PHOTO_BYTES = 12_000_000
PRICE_UNITS = ("컷", "건", "시간")


def connect():
    if cloud.postgres():
        raise RuntimeError("Local SQLite is disabled in Postgres mode")
    db = sqlite3.connect(DATA / "web.sqlite", check_same_thread=False)
    db.row_factory = sqlite3.Row
    return db


@contextmanager
def transaction():
    if cloud.postgres():
        with cloud.transaction() as db:
            yield db
    else:
        with closing(connect()) as db, db:
            yield db


def locked(sql):
    return sql + " FOR UPDATE" if cloud.postgres() else sql


def decode(value):
    return json.loads(value) if isinstance(value, str) else value


def encode(x):
    return json.dumps(x, ensure_ascii=False)


def demo_viewer_password(uid):
    if uid not in range(101, 107):
        return ""
    password = os.getenv(f"PPA_DEMO_CHAT_VIEWER_PASSWORD_{uid}", "")
    return password if 12 <= len(password.strip()) and len(password) <= 128 else ""


def init():
    with transaction() as db:
        if cloud.postgres():
            cloud.check_schema(db)
        else:
            db.executescript("""
        CREATE TABLE IF NOT EXISTS social_accounts(provider TEXT,subject TEXT,uid INTEGER REFERENCES users(id),PRIMARY KEY(provider,subject));
        CREATE TABLE IF NOT EXISTS social_flows(token TEXT PRIMARY KEY,provider TEXT,state TEXT,role TEXT,subject TEXT,expires REAL);
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, email TEXT UNIQUE, name TEXT,
        role TEXT, salt TEXT, pw TEXT, active INTEGER DEFAULT 1, profile TEXT DEFAULT '{}');
        CREATE TABLE IF NOT EXISTS companies(uid INTEGER PRIMARY KEY REFERENCES users(id), name TEXT NOT NULL, registration TEXT, overseas INTEGER NOT NULL, industry TEXT NOT NULL, size TEXT NOT NULL, referrer TEXT);
        CREATE TABLE IF NOT EXISTS demo_chat_viewers(uid INTEGER PRIMARY KEY REFERENCES users(id));
        CREATE TABLE IF NOT EXISTS demo_chat_setup(name TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS inquiries(id INTEGER PRIMARY KEY, company TEXT, email TEXT, message TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS support_request_receipts(brand_id INTEGER NOT NULL, request_id TEXT NOT NULL, payload_digest TEXT NOT NULL, PRIMARY KEY(brand_id,request_id));
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, uid INTEGER, expires REAL);
        CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, brand INTEGER, studio INTEGER, doc TEXT);
        CREATE TABLE IF NOT EXISTS shoot_posts(
            id INTEGER PRIMARY KEY AUTOINCREMENT, brand INTEGER NOT NULL REFERENCES users(id),
            request_key TEXT NOT NULL, deadline TEXT NOT NULL, brief TEXT NOT NULL,
            job_id INTEGER UNIQUE REFERENCES jobs(id), cancelled INTEGER NOT NULL DEFAULT 0,
            CHECK(job_id IS NULL OR cancelled=0), UNIQUE(brand,request_key));
        CREATE TABLE IF NOT EXISTS shoot_bids(
            id INTEGER PRIMARY KEY AUTOINCREMENT, post_id INTEGER NOT NULL REFERENCES shoot_posts(id),
            studio INTEGER NOT NULL REFERENCES users(id), proposal TEXT NOT NULL, UNIQUE(post_id,studio));
        CREATE INDEX IF NOT EXISTS bids_by_studio ON shoot_bids(studio,post_id);
        CREATE TABLE IF NOT EXISTS project_messages(
            id INTEGER PRIMARY KEY, job_id INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
            sender INTEGER NOT NULL REFERENCES users(id), request_id TEXT NOT NULL,
            body TEXT NOT NULL CHECK(length(body) BETWEEN 1 AND 2000), sent_at REAL NOT NULL,
            seen INTEGER NOT NULL DEFAULT 0 CHECK(seen IN (0,1)), UNIQUE(job_id,sender,request_id));
        CREATE INDEX IF NOT EXISTS messages_by_job ON project_messages(job_id,id);
        CREATE INDEX IF NOT EXISTS unseen_by_job ON project_messages(job_id,sender) WHERE seen=0;
        CREATE INDEX IF NOT EXISTS messages_by_sender ON project_messages(sender,sent_at);
        CREATE TABLE IF NOT EXISTS logs(id INTEGER PRIMARY KEY, msg TEXT);
        CREATE TABLE IF NOT EXISTS photos(id TEXT PRIMARY KEY, owner INTEGER, job INTEGER, public INTEGER, content_digest TEXT);
        """)
            db.execute("BEGIN IMMEDIATE")
            columns = {r["name"] for r in db.execute("PRAGMA table_info(users)")}
            for name, spec in (("joined_at", "REAL"), ("login_at", "REAL"),
                               ("is_qa", "INTEGER NOT NULL DEFAULT 0"),
                               ("review_status", "TEXT DEFAULT 'approved'"),
                               ("review_reason", "TEXT DEFAULT ''"), ("review_version", "INTEGER DEFAULT 0")):
                if name not in columns:
                    db.execute(f"ALTER TABLE users ADD COLUMN {name} {spec}")
            photo_columns = db.execute("PRAGMA table_info(photos)")
            if not any(row["name"] == "content_digest" for row in photo_columns):
                db.execute("ALTER TABLE photos ADD COLUMN content_digest TEXT")
            db.execute(
                "CREATE TABLE IF NOT EXISTS auth_attempts (client TEXT, at REAL)"
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS attempts_by_client ON auth_attempts(client,at)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS bookmarks(uid INTEGER, studio INTEGER, PRIMARY KEY(uid,studio))"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS questions(id INTEGER PRIMARY KEY, studio INTEGER, brand INTEGER, private INTEGER DEFAULT 0, body TEXT, answer TEXT, created TEXT)"
            )
        if DEMO and not cloud.postgres():
            for uid, name, profile in demo_catalog.profiles():
                db.execute(
                    "INSERT OR IGNORE INTO users(id,name,role,profile) VALUES(?,?,'studio',?)",
                    (uid, name, encode(profile)),
                )
                # Refresh untouched samples; keep studios edited by a tester.
                row = db.execute(
                    "SELECT profile FROM users WHERE id=?", (uid,)
                ).fetchone()
                if demo_catalog.is_untouched(decode(row["profile"])):
                    db.execute(
                        "UPDATE users SET name=?,profile=? WHERE id=?",
                        (name, encode(profile), uid),
                    )
            db.execute(
                "INSERT OR IGNORE INTO users(id,name,role) VALUES(9,'모노 브랜드','brand'),(10,'운영팀','admin')"
            )
            if not db.execute("SELECT 1 FROM demo_chat_setup WHERE name='viewers-v1'").fetchone():
                for number in range(1, 7):
                    uid = 100 + number
                    # Never overwrite or grant an already existing account.
                    if not db.execute("SELECT 1 FROM users WHERE id=?", (uid,)).fetchone():
                        db.execute("INSERT INTO users(id,name,role) VALUES(?,?,'chat_viewer')", (uid, f"시연 열람자 {number}"))
                        db.execute("INSERT INTO demo_chat_viewers(uid) VALUES(?)", (uid,))
                db.execute("INSERT INTO demo_chat_setup(name) VALUES('viewers-v1')")
            if db.execute(
                "INSERT OR IGNORE INTO demo_chat_setup(name) VALUES('viewer-passwords-v1')"
            ).rowcount:
                db.execute(
                    "DELETE FROM sessions WHERE uid IN (SELECT id FROM users WHERE role='chat_viewer')"
                )
        if not DEMO and os.getenv("PPA_ADMIN_PASSWORD"):
            if len(os.environ["PPA_ADMIN_PASSWORD"].strip()) < 12:
                raise ValueError(
                    "PPA_ADMIN_PASSWORD must contain at least 12 characters"
                )
            salt = secrets.token_hex(16)
            db.execute(
                "INSERT INTO users(email,name,role,salt,pw) VALUES('admin@ppadeon.local','운영자','admin',?,?) ON CONFLICT(email) DO NOTHING",
                (salt, hasher.hash(os.environ["PPA_ADMIN_PASSWORD"])),
            )


def require(ok, msg="접근 권한이 없습니다.", code=403):
    if not ok:
        raise HTTPException(code, msg)


def check(ok, msg="입력 내용을 확인해 주세요."):
    require(ok, msg, 400)


def tx(req: Request):
    with transaction() as db:
        if req.method != "GET":
            require(req.headers.get("x-ppadeon") == "web")
            if not cloud.postgres():
                db.execute("BEGIN IMMEDIATE")
        yield db


@contextmanager
def write_transaction(req: Request):
    errors = (sqlite3.OperationalError,)
    if cloud.postgres():
        import psycopg

        errors = (psycopg.OperationalError, psycopg.InterfaceError)
    try:
        with contextmanager(tx)(req) as db:
            yield db
    except errors:
        raise HTTPException(503, "저장에 실패했습니다. 잠시 후 다시 시도해 주세요.") from None


def me(req: Request, db=Depends(tx)):
    user = db.execute(
        "SELECT users.* FROM users JOIN sessions ON users.id=uid WHERE token=? AND expires>?",
        (session_id(req), time.time()),
    ).fetchone()
    if user and cloud.AWS:
        require(aws_account_allowed(user, req))
    if user and user["role"] == "admin":
        require(cloud.admin_allowed(req))
    # A new member has no market permissions until their one-time selection.
    if user and user["role"] == "brand" and decode(user["profile"]).get("onboarding"):
        require(req.url.path in ("/api/state", "/api/membership", "/api/password"),
                "회원 정보에서 활동 유형을 먼저 선택해 주세요.")
    return user


def is_qa(u):
    return "is_qa" in u.keys() and u["is_qa"] == 1


def aws_account_allowed(user, req):
    if not user or not user["active"]:
        return False
    if not is_qa(user):
        return True
    if not cloud.internal_qa_login() or user["role"] not in ("brand", "studio"):
        return False
    # External access changes only the network check for the allowlist below.
    # Apply it on every session check as well as when issuing a new session.
    if os.getenv("PPA_QA_EXTERNAL_LOGIN") != "1" and req.headers.getlist("x-ppa-office") != ["1"]:
        return False
    role, email = user["role"], user["email"]
    # Existing QA personas only. A separate opt-in lets us suspend shared team credentials.
    count = 10 if role == "brand" else 46
    if email in {f"{role}{i:02d}@qa.ppadeon.example" for i in range(1, count + 1)}:
        return True
    return os.getenv("PPA_INTERNAL_TEAM_LOGIN") == "1" and email in {
        f"team-{role}{i:02d}@qa.ppadeon.example" for i in range(1, 6)
    }


def public(u):
    result = dict(
        id=u["id"],
        name=u["name"],
        role=u["role"],
        active=u["active"],
        **decode(u["profile"]),
    )
    if is_qa(u):
        result["isQA"] = True
    return result


def string(b, key, n=500):
    v = b.get(key)
    check(
        isinstance(v, str) and 0 < len(v.strip()) <= n,
        f"필수 항목을 확인해 주세요 ({key}).",
    )
    return v.strip()


COOKIE = "__session" if cloud.CLOUD else ("ppd_demo24" if DEMO else "ppd_sid")


def session_id(req):
    return hashlib.sha256(req.cookies.get(COOKIE, "").encode()).hexdigest()


def number(b, k):
    n = str(b.get(k))
    check(n.isascii() and n.isdecimal() and len(n) <= 9, "금액을 확인해 주세요.")
    return int(n)


def positive_id(value):
    check(
        type(value) in (str, int)
        and str(value).isascii()
        and str(value).isdecimal()
        and len(str(value)) <= 15
        and int(value) > 0
    )
    return int(value)
