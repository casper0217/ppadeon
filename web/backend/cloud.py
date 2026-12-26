"""Deployment boundary. A Cloud Run instance must never fall back to disk."""

import json
import os
import re
from contextlib import contextmanager, nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory

CLOUD = os.getenv("PPA_CLOUD") == "1" or bool(os.getenv("K_SERVICE"))
ORIGIN = os.getenv("PPA_PUBLIC_URL", "").rstrip("/")
BUCKET = "ppadeon-photos"
DEMO_POSTGRES = os.getenv("PPA_DEMO_POSTGRES") == "1"


def postgres():
    return CLOUD or DEMO_POSTGRES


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


@contextmanager
def transaction(*, history=False, read_only=False):
    import psycopg
    from psycopg.rows import dict_row

    with TemporaryDirectory(prefix="ppa-db-ca-") if DEMO_POSTGRES else nullcontext() as temp:
        if DEMO_POSTGRES:
            dsn, certificate = demo_database_options()
            ca = Path(temp) / "supabase-ca.crt"
            ca.write_bytes(certificate.read_bytes())
            schemas = "ppadeon_chatbot_test, ppadeon_demo_app" if history else "ppadeon_demo_app"
        else:
            dsn, ca, schemas = os.environ["PPA_DATABASE_URL"], "system", "ppadeon"
        # Supavisor transaction pooling cannot retain session settings or prepared statements.
        with psycopg.connect(
            dsn,
            row_factory=dict_row,
            sslmode="verify-full",
            sslrootcert=str(ca),
            connect_timeout=8,
            prepare_threshold=None,
        ) as conn:
            if read_only:
                conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            conn.execute("SET LOCAL search_path = pg_catalog, " + schemas)
            conn.execute("SET LOCAL lock_timeout = '5s'")
            conn.execute("SET LOCAL statement_timeout = '15s'")
            yield Database(conn)
