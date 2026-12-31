"""Run against a disposable local PostgreSQL using PPA_TEST_POSTGRES_BIN and PPA_TEST_OPENSSL."""

import hashlib
import json
import os
import secrets
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier

import httpx
import pytest

from test_postgres_upload_recovery import postgres_cluster, until, upload_logs, web_process


def test_job_creation_replays_across_two_postgres_servers():
    binaries = os.getenv("PPA_TEST_POSTGRES_BIN")
    if not binaries:
        pytest.skip("Set PPA_TEST_POSTGRES_BIN to run the disposable PostgreSQL regression")
    with TemporaryDirectory(prefix="ppa-postgres-create-job-") as directory:
        folder = Path(directory)
        with postgres_cluster(
            folder, Path(binaries).resolve(), os.environ["PPA_TEST_OPENSSL"],
        ) as (db, dsn, certificate):
            app_data = folder / "app"
            app_data.mkdir()
            (app_data / ".env.demo-db.json").write_text(json.dumps({"dsn": dsn}), encoding="utf-8")
            (app_data / "supabase-ca.crt").write_bytes(certificate.read_bytes())
            studio = db.execute(
                """INSERT INTO ppadeon_demo_app.users(name,role,profile)
                   VALUES('Synthetic studio','studio','{"cover":"/photos/samples/A03_01_main.webp"}') RETURNING id""",
            ).fetchone()[0]
            brand = db.execute(
                "INSERT INTO ppadeon_demo_app.users(name,role) VALUES('Synthetic brand','brand') RETURNING id",
            ).fetchone()[0]
            token = secrets.token_hex(32)
            db.execute(
                "INSERT INTO ppadeon_demo_app.sessions(token,uid,expires) VALUES(%s,%s,%s)",
                (hashlib.sha256(token.encode()).hexdigest(), brand, time.time() + 600),
            )
            today = date.today().isoformat()
            payload = {
                "action": "new", "requestId": secrets.token_hex(16), "studio": studio,
                "title": "가상 촬영 의뢰", "criteria": "흰 배경", "budget": "500000",
                "sample": today, "shoot": today, "due": today,
                "products": [{"name": "가상 제품", "views": [{"label": "정면", "count": 1}]}],
            }

            def submit(server, body=payload):
                with httpx.Client(cookies={"ppd_demo24": token}, trust_env=False, timeout=15) as client:
                    return client.post(server + "/api/job", json=body, headers={"x-ppadeon": "web"})

            def jobs():
                return db.execute(
                    "SELECT id,doc FROM ppadeon_demo_app.jobs WHERE brand=%s ORDER BY id", (brand,),
                ).fetchall()

            assert jobs() == []
            worker = {"worker": __file__}
            with web_process(app_data, "", "lose-create-response", **worker) as (server, process, _):
                with pytest.raises((httpx.ReadError, httpx.RemoteProtocolError)):
                    submit(server)
                assert process.wait(timeout=10) == 79
            (project, saved), = jobs()
            assert saved["status"] == "견적 요청"
            assert len(saved["events"]) == 1
            print("connection lost after commit: projects=1, initial events=1")

            with (
                web_process(app_data, "", "replay-first", **worker) as (first, first_worker, first_log),
                web_process(app_data, "", "replay-second", **worker) as (second, second_worker, second_log),
                ThreadPoolExecutor(max_workers=2) as pool,
            ):
                assert first_worker.pid != second_worker.pid
                start_together = Barrier(2, timeout=3)

                def retry(server):
                    start_together.wait()
                    return submit(server)

                def retries_waiting_on_postgres():
                    db.execute("SELECT pg_stat_clear_snapshot()")
                    return db.execute(
                        """SELECT count(*) FROM pg_stat_activity
                           WHERE usename='ppadeon_demo_api' AND wait_event_type='Lock'
                             AND query LIKE 'SELECT id FROM users WHERE id=%FOR UPDATE'""",
                    ).fetchone()[0] == 2

                with db.transaction():
                    db.execute("SELECT id FROM ppadeon_demo_app.users WHERE id=%s FOR UPDATE", (brand,))
                    first_retry = pool.submit(retry, first)
                    second_retry = pool.submit(retry, second)
                    until(retries_waiting_on_postgres, timeout=3)
                print("two independent server requests observed waiting on the same PostgreSQL row")
                for future, log in ((first_retry, first_log), (second_retry, second_log)):
                    response = future.result(timeout=15)
                    assert response.status_code == 200 and response.json() == project
                    request_id = response.headers["x-request-id"]
                    until(lambda: any(
                        entry["request_id"] == request_id and entry["outcome"] == "replayed"
                        for entry in upload_logs(log, "media_request")
                    ))
                assert jobs() == [(project, saved)]
                print("both retries: HTTP 200 and the same project ID; projects=1, initial events=1")

                changed = submit(second, {**payload, "title": "다른 의뢰 내용"})
                assert changed.status_code == 409
                assert "이미 저장된 의뢰" in changed.json()["detail"]
                assert jobs() == [(project, saved)]
                print("changed payload using the same request ID: HTTP 409; DB unchanged")
    assert not folder.exists()
    print("temporary PostgreSQL cluster removed")


def creation_worker(port, phase):
    import uvicorn
    from backend import storage

    # The project creation route has no Storage dependency.
    storage.check_bucket = lambda: None
    from server import app as real_app

    async def app(scope, receive, send):
        async def lose_response(message):
            if (
                phase == "lose-create-response"
                and scope["type"] == "http" and scope["method"] == "POST"
                and scope["path"] == "/api/job"
                and message["type"] == "http.response.start" and message["status"] == 200
            ):
                os._exit(79)
            await send(message)

        await real_app(scope, receive, lose_response)

    uvicorn.run(app, host="127.0.0.1", port=int(port), access_log=False)


if __name__ == "__main__":
    creation_worker(sys.argv[1], sys.argv[3])
