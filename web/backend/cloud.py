"""Explicit environments. A remote deployment must never fall back to disk."""

import json
import os
import re
from contextlib import contextmanager, nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory

TARGET = os.getenv("PPA_TARGET", "").strip()
if TARGET not in ("", "aws"):
    raise RuntimeError("Unknown PPA_TARGET")
AWS = TARGET == "aws"
CLOUD = AWS or os.getenv("PPA_CLOUD") == "1" or bool(os.getenv("K_SERVICE"))
ORIGIN = os.getenv("PPA_PUBLIC_URL", "").rstrip("/")
BUCKET = "ppadeon-photos"
DEMO_POSTGRES = os.getenv("PPA_DEMO_POSTGRES") == "1"
LOCAL_POSTGRES = os.getenv("PPA_LOCAL_POSTGRES") == "1"
if LOCAL_POSTGRES and (CLOUD or DEMO_POSTGRES or os.getenv("PPA_DEMO") == "1"):
    raise RuntimeError("Local QA cannot be combined with cloud or demo mode")


def postgres():
    return CLOUD or DEMO_POSTGRES or LOCAL_POSTGRES


def remote_storage():
    return postgres() and not LOCAL_POSTGRES


def delivery_enabled():
    return AWS or not remote_storage()


def internal_qa_login():
    # Opt in only on the access-restricted AWS rehearsal deployment.
    return AWS and os.getenv("PPA_INTERNAL_QA_LOGIN") == "1"


def admin_allowed(req):
    if LOCAL_POSTGRES:
        return req.scope.get("qa_admin_allowed", False)
    if AWS:
        return req.scope.get("aws_admin_allowed", False)
    return True


def demo_database_options():
    if CLOUD or os.getenv("PPA_DEMO") != "1" or os.getenv("PPA_LAN_HOSTS"):
        raise RuntimeError("Demo Postgres requires a loopback-only demo server")
    from psycopg.conninfo import conninfo_to_dict

    folder = Path(os.environ["PPA_DATA"])
    try:
        dsn = json.loads((folder / ".env.demo-db.json").read_text(encoding="utf-8-sig"))["dsn"]
        info = conninfo_to_dict(dsn)
        if info.get("user", "").split(".")[0] != "ppadeon_demo_api":
            raise ValueError
        return dsn, folder / "supabase-ca.crt"
    except (OSError, ValueError, KeyError):
        raise RuntimeError("Configure the dedicated demo database login") from None


def validate():
    if os.getenv("PPA_DEMO") == "1" or os.getenv("PPA_LAN_HOSTS"):
        raise RuntimeError("Disable demo and LAN modes for cloud deployment")
    if not re.fullmatch(r"https://[a-zA-Z0-9.-]+", ORIGIN):
        raise RuntimeError("PPA_PUBLIC_URL must be the HTTPS Hosting origin")
    if AWS:
        from .aws_store import validate_config, database_options
        validate_config()
        database_options(os.environ["PPA_DATABASE_URL"], api=True)
        return
    if not re.fullmatch(
        r"https://[a-z0-9-]+\.supabase\.co", os.getenv("SUPABASE_URL", "")
    ):
        raise RuntimeError("Missing or invalid SUPABASE_URL")
    if not os.getenv("SUPABASE_SECRET_KEY", "").startswith("sb_secret_"):
        raise RuntimeError("Set the backend Supabase secret key")
    from psycopg.conninfo import conninfo_to_dict

    try:
        info = conninfo_to_dict(os.environ["PPA_DATABASE_URL"])
    except Exception:
        raise RuntimeError("Missing or invalid PPA_DATABASE_URL") from None
    if not (
        info.get("host")
        and info.get("password")
        and info.get("user", "").split(".")[0] == "ppadeon_api"
    ):
        raise RuntimeError("Use the dedicated ppadeon_api database login")


class Database:
    """Small DB-API bridge for the application's fixed SQL with ? parameters."""

    def __init__(self, connection):
        self.connection = connection

    def execute(self, statement, params=()):
        return self.connection.execute(statement.replace("?", "%s"), params)

    def executemany(self, statement, params):
        with self.connection.cursor() as cur:
            cur.executemany(statement.replace("?", "%s"), params)


def require_migration(db, migration, query):
    from psycopg.errors import InsufficientPrivilege, UndefinedColumn, UndefinedTable

    try:
        db.execute(query)
    except (InsufficientPrivilege, UndefinedColumn, UndefinedTable):
        raise RuntimeError(f"PostgreSQL schema or API grants missing: {migration}") from None


def check_history_schema(db):
    require_migration(
        db, "20261225000100_chat_history.sql",
        "SELECT brand_id,request_id,question,response,deleted_at FROM chat_turns LIMIT 0",
    )


def check_support_schema(db, *, legacy=False):
    table = "ppadeon_chatbot_test.support_request_receipts" if legacy else "support_request_receipts"
    require_migration(
        db, "20261226000200_support_request_receipts.sql",
        f"SELECT brand_id,request_id,payload_digest FROM {table} LIMIT 0",
    )


def check_schema(db):
    if CLOUD or LOCAL_POSTGRES:
        require_migration(db, "20261230000100_project_messages.sql",
                          "SELECT id,job_id,sender,request_id,body,sent_at,seen FROM project_messages LIMIT 0")
        if LOCAL_POSTGRES or AWS:
            require_migration(db, "20261231000100_shoot_board.sql",
                              "SELECT p.job_id,b.proposal FROM shoot_posts p JOIN shoot_bids b ON p.id=b.post_id LIMIT 0")
            require_migration(db, "20261228000300_questions.sql", "SELECT id FROM questions LIMIT 0")
        require_migration(db, "20261228000200_qa_members.sql", "SELECT is_qa FROM users LIMIT 0")
        require_migration(db, "20261228000100_admin_operations.sql",
            "SELECT joined_at, login_at, review_status, review_reason, review_version FROM users LIMIT 0")
    require_migration(db, "20261224000100_ppadeon.sql", "SELECT id FROM users LIMIT 0")
    require_migration(
        db, "20261226000100_photo_content_digest.sql",
        "SELECT content_digest FROM photos LIMIT 0",
    )
    legacy_support = DEMO_POSTGRES and os.getenv("PPA_SUPPORT_SUPABASE_TEST") == "1"
    if not legacy_support:
        check_support_schema(db)
    if DEMO_POSTGRES:
        with transaction(history=True, read_only=True) as history_db:
            check_history_schema(history_db)
            if legacy_support:
                check_support_schema(history_db, legacy=True)
    else:
        check_history_schema(db)


@contextmanager
def transaction(*, history=False, read_only=False):
    import psycopg
    from psycopg.rows import dict_row

    with TemporaryDirectory(prefix="ppa-db-ca-") if DEMO_POSTGRES else nullcontext() as temp:
        if LOCAL_POSTGRES:
            dsn = ""
            schemas = "ppadeon"
            options = dict(host="127.0.0.1", hostaddr="127.0.0.1", port=55432,
                           dbname="ppadeon_local", user="ppadeon_api",
                           password=os.environ["PPA_LOCAL_DB_PASSWORD"], sslmode="disable")
        elif AWS:
            from .aws_store import database_options
            dsn = os.environ["PPA_DATABASE_URL"]
            options = database_options(dsn, api=True)
            schemas = "ppadeon"
        elif DEMO_POSTGRES:
            dsn, certificate = demo_database_options()
            ca = Path(temp) / "supabase-ca.crt"
            ca.write_bytes(certificate.read_bytes())
            schemas = "ppadeon_chatbot_test, ppadeon_demo_app" if history else "ppadeon_demo_app"
        else:
            dsn = os.environ["PPA_DATABASE_URL"]
            ca = Path(__file__).with_name("prod-ca-2021.crt")
            schemas = "ppadeon"
        if not LOCAL_POSTGRES and not AWS:
            options = dict(sslmode="verify-full", sslrootcert=str(ca))
        # Supavisor transaction pooling cannot retain session settings or prepared statements.
        with psycopg.connect(
            dsn,
            row_factory=dict_row,
            **options,
            connect_timeout=8,
            prepare_threshold=None,
        ) as conn:
            if read_only:
                conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            conn.execute("SET LOCAL search_path = pg_catalog, " + schemas)
            conn.execute("SET LOCAL lock_timeout = '5s'")
            conn.execute("SET LOCAL statement_timeout = '15s'")
            yield Database(conn)
