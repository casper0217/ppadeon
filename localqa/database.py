"""Isolated PostgreSQL 17 for the QA host. No production .env or cloud connections."""

import hashlib
import os
import re
import secrets
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT / "runtime" / "localqa"
CLUSTER = HOME / "pgdata"
MEDIA = HOME / "photos"
PORT = 55432
OWNER = "ppadeon_local_owner"
NAME = "ppadeon_local"
BIN = Path(
    os.environ.get("PPA_PG_BIN")
    or ROOT / "web/data/pg-tools/node_modules/@embedded-postgres/windows-x64/native/bin"
)
MIGRATIONS = ROOT / "supabase/migrations"


def create_home():
    if not HOME.exists():
        HOME.mkdir(parents=True)
        if os.name == "nt":
            user = subprocess.check_output(["whoami"], text=True).strip()
            subprocess.run(
                [
                    "icacls",
                    str(HOME),
                    "/inheritance:r",
                    "/grant:r",
                    user + ":(OI)(CI)F",
                    "*S-1-5-18:(OI)(CI)F",
                ],
                check=True,
            )
        else:
            HOME.chmod(0o700)
    MEDIA.mkdir(exist_ok=True)
    for name in ("owner", "api"):
        path = HOME / name
        if not path.exists():
            if CLUSTER.exists():
                raise RuntimeError("Missing local credentials. Restore the QA backup.")
            path.write_text(secrets.token_urlsafe(32), encoding="ascii")


def connect():
    return psycopg.connect(
        host="127.0.0.1",
        port=PORT,
        dbname=NAME,
        user=OWNER,
        password=(HOME / "owner").read_text("ascii"),
        connect_timeout=5,
        sslmode="disable",
        prepare_threshold=None,
    )


def native(*args):
    with (HOME / "control.log").open("ab") as log:
        subprocess.run(
            [str(BIN / (args[0] + ".exe")), "-D", str(CLUSTER), *args[1:]],
            cwd=HOME,
            check=True,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
        )


def start_db():
    create_home()
    if (HOME / "compose").exists():
        subprocess.run(
            [
                "docker",
                "compose",
                "--env-file",
                str(HOME / "compose"),
                "-f",
                str(ROOT / "localqa/compose.yaml"),
                "up",
                "-d",
                "--wait",
            ],
            check=True,
        )
        return
    if not (BIN / "initdb.exe").exists():
        raise RuntimeError(
            "Set PPA_PG_BIN to a PostgreSQL 17 bin directory or use compose-init."
        )
    fresh = not CLUSTER.exists()
    if fresh:
        native(
            "initdb",
            "-U",
            OWNER,
            "--auth=scram-sha-256",
            "--pwfile=" + str(HOME / "owner"),
            "--encoding=UTF8",
            "--locale=C",
        )
        with (CLUSTER / "postgresql.conf").open("a", encoding="ascii") as config:
            config.write(
                f"\nlisten_addresses = '127.0.0.1'\nport = {PORT}\ntimezone = 'Asia/Seoul'\n"
            )
    if subprocess.run(
        [str(BIN / "pg_ctl.exe"), "-D", str(CLUSTER), "status"],
        stdout=subprocess.DEVNULL,
        check=False,
    ).returncode:
        native("pg_ctl", "-w", "-l", str(HOME / "postgres.log"), "start")
    with psycopg.connect(
        host="127.0.0.1",
        port=PORT,
        dbname="postgres",
        user=OWNER,
        password=(HOME / "owner").read_text("ascii"),
        autocommit=True,
        sslmode="disable",
        connect_timeout=5,
    ) as db:
        if not db.execute(
            "SELECT 1 FROM pg_database WHERE datname=%s", (NAME,)
        ).fetchone():
            db.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(NAME)))


def migrate():
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(871555432)")
        db.execute(
            "CREATE TABLE IF NOT EXISTS public.localqa_migrations(name text PRIMARY KEY, digest text NOT NULL)"
        )
        done = dict(db.execute("SELECT name,digest FROM public.localqa_migrations"))
        if not done:
            for role in ("anon", "authenticated"):
                db.execute(
                    sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(role))
                )
        for path in sorted(MIGRATIONS.glob("*.sql")):
            script = path.read_text(encoding="utf-8-sig")
            digest = hashlib.sha256(script.encode()).hexdigest()
            if path.name in done:
                if done[path.name] != digest:
                    raise RuntimeError("Applied SQL changed: " + path.name)
                continue
            # The migration set is applied atomically, including files with outer BEGIN/COMMIT.
            db.execute(re.sub(r"(?im)^(?:BEGIN|COMMIT);[ \t]*$", "", script))
            db.execute(
                "INSERT INTO public.localqa_migrations VALUES (%s,%s)",
                (path.name, digest),
            )
            print("Applied", path.name)
        if not done:
            db.execute(
                sql.SQL("ALTER ROLE ppadeon_api PASSWORD {}").format(
                    sql.Literal((HOME / "api").read_text("ascii"))
                )
            )


def reset_sequences(db):
    for name in ("users", "jobs", "logs", "inquiries", "questions", "chat_turns", "project_messages", "shoot_posts", "shoot_bids"):
        db.execute(
            sql.SQL(
                "SELECT setval(%s::regclass,coalesce(max(id),1),count(*)>0) FROM ppadeon.{}"
            ).format(sql.Identifier(name)),
            ("ppadeon." + name + "_id_seq",),
        )


def first_admin():
    from getpass import getpass

    from argon2 import PasswordHasher

    with connect() as db:
        if db.execute("SELECT 1 FROM ppadeon.users WHERE role='admin'").fetchone():
            raise SystemExit("Local admin already exists")
        password = getpass("New local QA admin password: ")
        if not 12 <= len(password.strip()) <= 128 or password != getpass("Repeat: "):
            raise SystemExit("Use 12-128 characters and confirm the password")
        db.execute(
            "INSERT INTO ppadeon.users(email,name,role,salt,pw) "
            "VALUES ('admin@ppadeon.local','운영자','admin','',%s)",
            (PasswordHasher().hash(password),),
        )


def import_sqlite(path):
    """Only the intentional, local QA database. Never import sessions or OAuth flow tokens."""
    path = path.resolve(strict=True)
    backup = HOME / ("before-import-" + time.strftime("%Y%m%d-%H%M%S"))
    backup.mkdir()
    source = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    snapshot = sqlite3.connect(backup / "web.sqlite")
    source.backup(snapshot)
    source.close()
    with connect() as db:
        if db.execute("SELECT 1 FROM ppadeon.users LIMIT 1").fetchone():
            raise RuntimeError("Refusing to overwrite existing local users")
        if snapshot.execute(
            "SELECT count(*) FROM users WHERE role!='admin' AND is_qa!=1"
        ).fetchone()[0]:
            raise RuntimeError("Expected a QA-only snapshot")
        for (key,) in snapshot.execute("SELECT id FROM photos"):
            if not re.fullmatch(r"[0-9a-f]{36}\.(jpg|png)", key):
                raise ValueError("Invalid photo key")
            shutil.copyfile(path.parent / key, backup / key)
            if (MEDIA / key).exists() and (MEDIA / key).read_bytes() != (
                backup / key
            ).read_bytes():
                raise RuntimeError("Existing image would be overwritten")
            shutil.copyfile(backup / key, MEDIA / key)
        for name in (
            "users",
            "companies",
            "jobs",
            "shoot_posts",
            "shoot_bids",
            "project_messages",
            "photos",
            "bookmarks",
            "logs",
            "questions",
            "inquiries",
            "support_request_receipts",
        ):
            if name in ("project_messages", "shoot_posts", "shoot_bids") and not snapshot.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
            ).fetchone():
                continue
            cur = snapshot.execute("SELECT * FROM " + name)
            cols = [c[0] for c in cur.description]
            stmt = sql.SQL(
                "INSERT INTO ppadeon.{} ({}) OVERRIDING SYSTEM VALUE VALUES ({})"
            ).format(
                sql.Identifier(name),
                sql.SQL(",").join(map(sql.Identifier, cols)),
                sql.SQL(",").join(sql.Placeholder() for _ in cols),
            )
            count = 0
            for row in cur:
                db.execute(stmt, row)
                count += 1
            print(name, count)
        reset_sequences(db)
    snapshot.close()
    print("Original QA snapshot preserved at", backup)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "compose-init":
        if CLUSTER.exists():
            raise SystemExit("Native cluster already configured")
        create_home()
        (HOME / "compose").touch()
    elif cmd == "stop":
        if (HOME / "compose").exists():
            subprocess.run(
                [
                    "docker",
                    "compose",
                    "--env-file",
                    str(HOME / "compose"),
                    "-f",
                    str(ROOT / "localqa/compose.yaml"),
                    "stop",
                ],
                check=True,
            )
        else:
            native("pg_ctl", "-m", "fast", "-w", "stop")
        sys.exit()
    elif cmd not in ("init", "import", "create-admin"):
        raise SystemExit(
            "Use init, compose-init, create-admin, import <sqlite> or stop"
        )
    start_db()
    migrate()
    if cmd == "import":
        import_sqlite(Path(sys.argv[2]))
    if cmd == "create-admin":
        first_admin()
