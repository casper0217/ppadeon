"""Smoke test for board migrations and the actual application role, using an isolated local cluster."""

import os
from pathlib import Path

import pytest
from fastapi import HTTPException, Request

from test_board import bid, brief
from test_postgres_upload_recovery import postgres_cluster


def test_board_grants_and_selected_terms(tmp_path, monkeypatch):
    binaries = os.getenv("PPA_TEST_POSTGRES_BIN")
    if not binaries:
        pytest.skip(
            "Set PPA_TEST_POSTGRES_BIN for the disposable PostgreSQL regression"
        )
    import psycopg
    from psycopg.rows import dict_row

    from backend import board, cloud

    monkeypatch.setattr(cloud, "postgres", lambda: True)
    with postgres_cluster(
        tmp_path, Path(binaries).resolve(), os.environ["PPA_TEST_OPENSSL"]
    ) as cluster:
        _, dsn, certificate = cluster
        with psycopg.connect(
            dsn,
            sslmode="verify-full",
            sslrootcert=str(certificate),
            connect_timeout=5,
            row_factory=dict_row,
        ) as conn:
            conn.execute("SET LOCAL ROLE ppadeon_api")
            conn.execute("SET LOCAL search_path = pg_catalog, ppadeon_demo_app")
            db = cloud.Database(conn)
            assert not db.execute(
                "SELECT has_column_privilege('shoot_posts','brand','UPDATE') AS permitted"
            ).fetchone()["permitted"]
            brand = db.execute(
                "INSERT INTO users(name,role) VALUES('Test brand','brand') RETURNING *"
            ).fetchone()
            studio = db.execute(
                "INSERT INTO users(name,role,profile) VALUES('Test studio','studio',?) RETURNING *",
                ('{"cover":"/photos/samples/A03_01_main.webp"}',),
            ).fetchone()
            data = brief()
            post = board.publish(data, brand, db)
            board.edit(post, dict(data, title="수정된 의뢰", revision=0), brand, db)
            initial = board.apply(post, dict(bid(), revision=1), studio, db)
            replacement = board.apply(
                post, dict(bid(600000), revision=1, replace=initial), studio, db
            )
            req = Request({"type": "http"})
            with pytest.raises(HTTPException) as stale:
                board.select(post, {"bid": initial}, req, brand, db)
            assert stale.value.status_code == 409
            job = board.select(post, {"bid": replacement}, req, brand, db)
            doc = db.execute("SELECT doc FROM jobs WHERE id=?", (job,)).fetchone()[
                "doc"
            ]
            assert doc["title"] == "수정된 의뢰"
            assert doc["selectedBid"]["budget"] == 600000
            assert doc["status"] == "견적 요청"
