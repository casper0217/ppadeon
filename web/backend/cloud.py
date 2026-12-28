"""Deployment boundary. A Cloud Run instance must never fall back to disk."""

import os
import re
from contextlib import contextmanager
from pathlib import Path

CLOUD = os.getenv("PPA_CLOUD") == "1" or bool(os.getenv("K_SERVICE"))
ORIGIN = os.getenv("PPA_PUBLIC_URL", "").rstrip("/")
BUCKET = "ppadeon-photos"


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
def transaction():
    import psycopg
    from psycopg.rows import dict_row

    # Supavisor transaction pooling cannot retain session settings or prepared statements.
    with psycopg.connect(
        os.environ["PPA_DATABASE_URL"],
        row_factory=dict_row,
        sslmode="verify-full",
        sslrootcert=str(Path(__file__).with_name("prod-ca-2021.crt")),
        connect_timeout=8,
        prepare_threshold=None,
    ) as conn:
        conn.execute("SET LOCAL search_path = pg_catalog, ppadeon")
        conn.execute("SET LOCAL lock_timeout = '5s'")
        conn.execute("SET LOCAL statement_timeout = '15s'")
        yield Database(conn)
