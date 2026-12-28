"""Two web servers, two disposable PostgreSQL clusters, and no external model."""

import hashlib
import json
import os
import secrets
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import httpx
import pytest
from test_postgres_upload_recovery import WEB, postgres_cluster, until, web_process


def control_cluster(folder, binaries, action):
    executable = binaries / ("pg_ctl.exe" if os.name == "nt" else "pg_ctl")
    options = ["-m", "fast"] if action == "stop" else ["-l", "postgres.log"]
    command_log = folder / "cluster-control.log"
    with command_log.open("wb") as output:
        result = subprocess.run(
            [str(executable), "-D", "db", "-w", "-t", "20", *options, action],
            cwd=folder, stdout=output, stderr=subprocess.STDOUT, timeout=30, check=False,
        )
    assert result.returncode == 0, command_log.read_text(errors="replace")


def test_chat_checkpoints_survive_worker_exit(monkeypatch):
    binaries = os.getenv("PPA_TEST_POSTGRES_BIN")
    if not binaries:
        pytest.skip("Set PPA_TEST_POSTGRES_BIN to run the disposable PostgreSQL regression")
    from psycopg.types.json import Jsonb

    monkeypatch.setenv("PPA_SUPPORT_SUPABASE_TEST", "0")

    with TemporaryDirectory(prefix="ppa-chat-checkpoint-") as directory:
        root = Path(directory)
        history_dir, checkpoint_dir, app_data = (root / name for name in ("history", "checkpoint", "app"))
        for path in (history_dir, checkpoint_dir, app_data):
            path.mkdir()
        args = (Path(binaries).resolve(), os.environ["PPA_TEST_OPENSSL"])
        with (
            postgres_cluster(history_dir, *args) as (db, dsn, certificate),
            postgres_cluster(checkpoint_dir, *args) as (stash, stash_dsn, stash_cert),
        ):
            schema = WEB.parent / "supabase/chatbot-recovery/001_answer_checkpoints.sql"
            stash.execute(schema.read_text(encoding="utf-8"))
            stash.execute("GRANT USAGE ON SCHEMA ppa_chat_checkpoint TO ppadeon_demo_api")
            stash.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ppa_chat_checkpoint.answers TO ppadeon_demo_api")
            monkeypatch.setenv("PPA_CHAT_CHECKPOINT_DSN", f"{stash_dsn} sslrootcert='{stash_cert.as_posix()}'")
            (app_data / ".env.demo-db.json").write_text(json.dumps({"dsn": dsn}), encoding="utf-8")
            (app_data / "supabase-ca.crt").write_bytes(certificate.read_bytes())

            def brand():
                uid = db.execute(
                    "INSERT INTO ppadeon_demo_app.users(name,role) VALUES('Same brand','brand') RETURNING id"
                ).fetchone()[0]
                token = secrets.token_hex(32)
                db.execute(
                    "INSERT INTO ppadeon_demo_app.sessions(token,uid,expires) VALUES(%s,%s,%s)",
                    (hashlib.sha256(token.encode()).hexdigest(), uid, time.time() + 900),
                )
                return uid, token

            owner, token = brand()
            other, other_token = brand()

            def post(server, path, payload, cookie=token):
                return httpx.post(
                    server + "/api/chatbot" + path, json=payload, cookies={"ppd_demo24": cookie},
                    headers={"x-ppadeon": "web"}, timeout=25, trust_env=False,
                )

            def request(server, key, question, cookie=token):
                response = post(server, "", {"requestId": str(key), "message": question}, cookie)
                assert response.headers["x-request-id"] == str(key)
                return response

            def rows(key):
                return db.execute(
                    "SELECT brand_id, question, response->>'answer', deleted_at IS NOT NULL "
                    "FROM ppadeon_demo_app.chat_turns WHERE request_id=%s ORDER BY brand_id",
                    (key,),
                ).fetchall()

            def pending(key):
                return stash.execute(
                    "SELECT brand_id, response->>'answer' FROM ppa_chat_checkpoint.answers "
                    "WHERE request_id=%s ORDER BY brand_id", (key,),
                ).fetchall()

            def calls(question):
                return (app_data / "model-calls").read_text(encoding="utf-8").splitlines().count(question)

            def crash(phase, key, question):
                with web_process(app_data, "", phase, worker=__file__) as (url, process, _):
                    with pytest.raises((httpx.RemoteProtocolError, httpx.ReadError)):
                        request(url, key, question)
                    assert process.wait(timeout=10) == 79
                assert rows(key) == []
                assert calls(question) == 1

            before, after, expired = uuid4(), uuid4(), uuid4()
            crash("before", before, "Before checkpoint")
            assert pending(before) == []
            crash("after", after, "After checkpoint")
            assert pending(after) == [(owner, "After checkpoint / call 1")]
            crash("after", expired, "Expired checkpoint")
            stash.execute(
                "UPDATE ppa_chat_checkpoint.answers SET expires_at=now()-interval '1 minute' WHERE request_id=%s",
                (expired,),
            )

            with (
                web_process(app_data, "", "server-a", worker=__file__) as (a, first, a_log),
                web_process(app_data, "", "server-b", worker=__file__) as (b, second, b_log),
                ThreadPoolExecutor(max_workers=2) as pool,
            ):
                assert first.pid != second.pid
                assert request(b, after, "Different question").status_code == 409
                assert request(b, after, "After checkpoint", "expired-session").status_code == 403
                assert request(b, after, "Other brand", other_token).json()["answer"] == "Other brand / call 1"
                assert pending(after) == [(owner, "After checkpoint / call 1")]

                (app_data / "checkpoint-unavailable").touch()
                assert request(a, after, "After checkpoint").status_code == 503
                assert calls("After checkpoint") == 1
                (app_data / "checkpoint-unavailable").unlink()

                saved_ids = {}
                for key, question, expected_calls in (
                    (before, "Before checkpoint", 2),
                    (after, "After checkpoint", 1),
                    (expired, "Expired checkpoint", 2),
                ):
                    futures = [pool.submit(request, url, key, question) for url in (a, b)]
                    first_response, second_response = [f.result(timeout=30) for f in futures]
                    assert first_response.status_code == second_response.status_code == 200
                    assert first_response.json() == second_response.json()
                    expected = f"{question} / call {expected_calls}"
                    assert first_response.json()["answer"] == expected
                    saved_ids[key] = first_response.json()["turnId"]
                    assert calls(question) == expected_calls
                    assert [row for row in rows(key) if row[0] == owner] == [(owner, question, expected, False)]
                    assert pending(key) == []
                    print(f"{question}: model calls={expected_calls}, owner history rows=1, checkpoints=0")

                # Simulate a checkpoint left behind by an earlier cleanup outage.
                stash.execute(
                    """INSERT INTO ppa_chat_checkpoint.answers VALUES (%s,%s,%s,%s,now()+interval '5 minutes')""",
                    (owner, after, hashlib.sha256(b"After checkpoint").hexdigest(),
                     Jsonb({"answer": "Must not be restored"})),
                )
                tid = saved_ids[after]
                assert post(b, "/history/delete", {"id": tid}, other_token).status_code == 404
                deleting = pool.submit(post, a, "/history/delete", {"id": tid})
                replaying = pool.submit(request, b, after, "After checkpoint")
                assert deleting.result(timeout=30).status_code == 200
                assert replaying.result(timeout=30).status_code in (200, 410)
                assert request(b, after, "After checkpoint").status_code == 410
                assert pending(after) == []
                assert calls("After checkpoint") == 1
                assert rows(after) == [
                    (owner, None, None, True), (other, "Other brand", "Other brand / call 1", False),
                ]
                print("Deletion, expiration, different account, and checkpoint outage verified")

                # Stage one answer, then interrupt each real database independently
                # before either server is allowed to commit the final history row.
                import psycopg

                key, question = uuid4(), "Alternating database outages"
                (app_data / "pause-after-checkpoint").touch()
                interrupted = pool.submit(request, a, key, question)
                until((app_data / "checkpoint-saved").exists)
                assert pending(key) == [(owner, question + " / call 1")]
                assert rows(key) == []
                try:
                    control_cluster(history_dir, args[0], "stop")
                    (app_data / "continue-after-checkpoint").touch()
                    assert interrupted.result(timeout=30).status_code == 503
                    assert request(b, key, question).status_code == 503
                    assert calls(question) == 1
                    assert pending(key) == [(owner, question + " / call 1")]
                    print("History database offline: both requests returned 503, one checkpoint retained")
                finally:
                    (app_data / "continue-after-checkpoint").touch()
                    if not (history_dir / "db/postmaster.pid").exists():
                        control_cluster(history_dir, args[0], "start")

                def history_rows():
                    with psycopg.connect(dsn, sslmode="verify-full", sslrootcert=str(certificate)) as conn:
                        return conn.execute(
                            "SELECT brand_id, response->>'answer' FROM ppadeon_demo_app.chat_turns WHERE request_id=%s",
                            (key,),
                        ).fetchall()

                assert history_rows() == []
                try:
                    control_cluster(checkpoint_dir, args[0], "stop")
                    retries = [pool.submit(request, url, key, question) for url in (a, b)]
                    assert [retry.result(timeout=30).status_code for retry in retries] == [503, 503]
                    assert calls(question) == 1
                    assert history_rows() == []
                    print("Checkpoint database offline: both requests returned 503, no new model call")
                finally:
                    if not (checkpoint_dir / "db/postmaster.pid").exists():
                        control_cluster(checkpoint_dir, args[0], "start")

                retries = [pool.submit(request, url, key, question) for url in (a, b)]
                responses = [retry.result(timeout=30) for retry in retries]
                assert [response.status_code for response in responses] == [200, 200]
                assert responses[0].json() == responses[1].json()
                assert responses[0].json()["answer"] == question + " / call 1"
                assert history_rows() == [(owner, question + " / call 1")]
                assert calls(question) == 1
                with psycopg.connect(stash_dsn, sslmode="verify-full", sslrootcert=str(stash_cert)) as conn:
                    assert conn.execute(
                        "SELECT count(*) FROM ppa_chat_checkpoint.answers WHERE request_id=%s", (key,),
                    ).fetchone()[0] == 0
                print("Both databases online: HTTP 200 on both servers, same turn, model calls=1, history rows=1")

                logs = a_log.read_text(encoding="utf-8") + b_log.read_text(encoding="utf-8")
                events = [
                    json.loads(line[line.index('{"event": "chatbot_'):])
                    for line in logs.splitlines() if '{"event": "chatbot_' in line
                ]
                request_events = [event for event in events if event["request_id"] == str(key)]
                stages = {(event["event"], event["stage"], event["status"]) for event in request_events}
                assert {
                    ("chatbot_db_attempt_failed", "history_write", 503),
                    ("chatbot_db_attempt_failed", "checkpoint_read", 503),
                    ("chatbot_request", "checkpoint_reused", 200),
                    ("chatbot_request", "history_reused", 200),
                } <= stages
                assert all(
                    set(event) <= {"event", "request_id", "stage", "status", "attempt", "will_retry", "error_type"}
                    for event in request_events
                )
                for private_value in (question, question + " / call 1", dsn, stash_dsn, token, other_token):
                    assert private_value not in logs
                from psycopg.conninfo import conninfo_to_dict

                for connection in (dsn, stash_dsn):
                    assert conninfo_to_dict(connection)["password"] not in logs
                print("Same request ID in response headers and all failure/reuse log stages; no private values logged")
    assert not root.exists()


def worker(port, phase):
    import psycopg
    import uvicorn

    from backend import chatbot, storage
    from backend.chatbot_checkpoint import AnswerCheckpoint

    data = Path(os.environ["PPA_DATA"])
    call_log = data / "model-calls"
    storage.check_bucket = lambda: None
    chatbot._pinterest_references = lambda _query: []

    def model(_instructions, _history, question):
        count = call_log.read_text(encoding="utf-8").splitlines().count(question) if call_log.exists() else 0
        with call_log.open("a", encoding="utf-8") as output:
            output.write(question + "\n")
        return f"{question} / call {count + 1}"

    chatbot._ask_llm = model
    write, read = AnswerCheckpoint.write, AnswerCheckpoint.read

    def checkpoint(self, digest, response):
        if phase != "before":
            write(self, digest, response)
        if phase in ("before", "after"):
            os._exit(79)
        pause = data / "pause-after-checkpoint"
        if pause.exists():
            pause.unlink()
            (data / "checkpoint-saved").touch()
            until((data / "continue-after-checkpoint").exists, timeout=25)

    def read_checkpoint(self, digest):
        if (data / "checkpoint-unavailable").exists():
            raise psycopg.OperationalError("synthetic checkpoint outage")
        return read(self, digest)

    AnswerCheckpoint.write = checkpoint
    AnswerCheckpoint.read = read_checkpoint
    from server import app

    uvicorn.run(app, host="127.0.0.1", port=int(port), access_log=False)


if __name__ == "__main__":
    worker(sys.argv[1], sys.argv[3])
