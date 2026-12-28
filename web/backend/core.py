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

from . import cloud, demo_catalog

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
SPECIALTIES = tuple(demo_catalog.PRICES)
MAX_CUTS = 5
PRICE_UNITS = ("컷", "건", "시간")


def connect():
    if cloud.CLOUD:
        raise RuntimeError("Local SQLite is disabled in cloud mode")
    db = sqlite3.connect(DATA / "web.sqlite", check_same_thread=False)
    db.row_factory = sqlite3.Row
    return db


@contextmanager
def transaction():
    if cloud.CLOUD:
        with cloud.transaction() as db:
            yield db
    else:
        with closing(connect()) as db, db:
            yield db


def locked(sql):
    return sql + " FOR UPDATE" if cloud.CLOUD else sql


def decode(value):
    return json.loads(value) if isinstance(value, str) else value


def encode(x):
    return json.dumps(x, ensure_ascii=False)


def init():
    with transaction() as db:
        if cloud.CLOUD:
            db.execute("SELECT id FROM users LIMIT 0")
        else:
            db.executescript("""
        CREATE TABLE IF NOT EXISTS social_accounts(provider TEXT,subject TEXT,uid INTEGER REFERENCES users(id),PRIMARY KEY(provider,subject));
        CREATE TABLE IF NOT EXISTS social_flows(token TEXT PRIMARY KEY,provider TEXT,state TEXT,role TEXT,subject TEXT,expires REAL);
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, email TEXT UNIQUE, name TEXT,
        role TEXT, salt TEXT, pw TEXT, active INTEGER DEFAULT 1, profile TEXT DEFAULT '{}');
        CREATE TABLE IF NOT EXISTS companies(uid INTEGER PRIMARY KEY REFERENCES users(id), name TEXT NOT NULL, registration TEXT, overseas INTEGER NOT NULL, industry TEXT NOT NULL, size TEXT NOT NULL, referrer TEXT);
        CREATE TABLE IF NOT EXISTS inquiries(id INTEGER PRIMARY KEY, company TEXT, email TEXT, message TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, uid INTEGER, expires REAL);
        CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, brand INTEGER, studio INTEGER, doc TEXT);
        CREATE TABLE IF NOT EXISTS logs(id INTEGER PRIMARY KEY, msg TEXT);
        CREATE TABLE IF NOT EXISTS photos(id TEXT PRIMARY KEY, owner INTEGER, job INTEGER, public INTEGER);
        """)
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
        if DEMO:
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
            if not cloud.CLOUD:
                db.execute("BEGIN IMMEDIATE")
        yield db


def me(req: Request, db=Depends(tx)):
    return db.execute(
        "SELECT users.* FROM users JOIN sessions ON users.id=uid WHERE token=? AND expires>?",
        (session_id(req), time.time()),
    ).fetchone()


def public(u):
    return dict(
        id=u["id"],
        name=u["name"],
        role=u["role"],
        active=u["active"],
        **decode(u["profile"]),
    )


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
