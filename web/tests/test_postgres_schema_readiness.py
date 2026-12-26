"""Check application startup against a disposable PostgreSQL migration set."""

import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from test_postgres_upload_recovery import WEB, postgres_cluster


def test_postgres_startup_rejects_missing_feature_migrations():
    binaries = os.getenv("PPA_TEST_POSTGRES_BIN")
    if not binaries:
        pytest.skip("Set PPA_TEST_POSTGRES_BIN to run the disposable PostgreSQL regression")

    with TemporaryDirectory(prefix="ppa-postgres-schema-ready-") as temp:
        folder = Path(temp)
        with postgres_cluster(
            folder, Path(binaries).resolve(), os.environ["PPA_TEST_OPENSSL"],
        ) as (db, dsn, certificate):
            assert db.execute("SELECT to_regclass('ppadeon_demo_app.chat_turns')").fetchone()[0]
            assert db.execute("SELECT to_regclass('ppadeon_demo_app.support_request_receipts')").fetchone()[0]
            assert db.execute(
                """SELECT EXISTS(SELECT 1 FROM information_schema.columns
                   WHERE table_schema='ppadeon_demo_app' AND table_name='photos'
                   AND column_name='content_digest' AND data_type='text')""",
            ).fetchone()[0]

            data = folder / "app"
            data.mkdir()
            (data / ".env.demo-db.json").write_text(json.dumps({"dsn": dsn}), encoding="utf-8")
            (data / "supabase-ca.crt").write_bytes(certificate.read_bytes())
            env = dict(
                os.environ,
                PPA_DEMO="1", PPA_DEMO_POSTGRES="1", PPA_CLOUD="0", K_SERVICE="",
                PPA_LAN_HOSTS="", PPA_DATA=str(data), PPA_SUPPORT_SUPABASE_TEST="0",
                PYTHONUTF8="1",
            )

            def start():
                return subprocess.run(
                    [sys.executable, "-c", "from backend.core import init; init()"],
                    cwd=WEB, env=env, capture_output=True, text=True, encoding="utf-8", timeout=15,
                )

            assert start().returncode == 0
            faults = [
                (
                    "DROP TABLE ppadeon_demo_app.chat_turns",
                    "20261225000100_chat_history.sql",
                ),
                (
                    "ALTER TABLE ppadeon_demo_app.photos DROP COLUMN content_digest",
                    "20261226000100_photo_content_digest.sql",
                ),
                (
                    "DROP TABLE ppadeon_demo_app.support_request_receipts",
                    "20261226000200_support_request_receipts.sql",
                ),
            ]
            for damage, migration in faults:
                db.execute(damage)
                result = start()
                assert result.returncode != 0 and migration in result.stderr, (
                    f"Startup did not identify the missing {migration}"
                )
                assert dsn not in result.stderr
                print(f"Startup rejected DB without {migration}")
                sql_file = WEB.parent / "supabase/migrations" / migration
                db.execute(sql_file.read_text(encoding="utf-8-sig").replace("ppadeon.", "ppadeon_demo_app."))
                assert start().returncode == 0
                print(f"Startup recovered after restoring {migration}")
    assert not folder.exists()
