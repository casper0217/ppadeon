"""Opt-in regression using a temporary local PostgreSQL cluster and Supabase bucket.

Set PPA_TEST_POSTGRES_BIN, PPA_TEST_OPENSSL, SUPABASE_URL and SUPABASE_SECRET_KEY.
From web, run python -m pytest -q -s tests/test_postgres_upload_recovery.py.
"""

import hashlib
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
import pytest
from PIL import Image

WEB = Path(__file__).resolve().parents[1]


def free_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def until(predicate, timeout=15):
    expires = time.monotonic() + timeout
    while time.monotonic() < expires:
        if predicate():
            return
        time.sleep(0.05)
    pytest.fail("Timed out waiting for the test process or lock")


@contextmanager
def postgres_cluster(folder, binary_folder, openssl):
    import psycopg
    from psycopg import sql

    def command(name):
        binary = binary_folder / name
        return str(binary.with_suffix(".exe") if os.name == "nt" else binary)

    def run(*args):
        command_log = folder / "postgres-command.log"
        with command_log.open("wb") as output:
            completed = subprocess.run(
                args, cwd=folder, stdout=output, stderr=subprocess.STDOUT, timeout=45,
            )
        if completed.returncode:
            pytest.fail(f"{Path(args[0]).name} failed: {command_log.read_text(errors='replace')}")

    password = secrets.token_hex(20)
    password_path = folder / "init-password"
    password_path.write_text(password + "\n", encoding="ascii")
    run(command("initdb"), "-D", "db", "-U", "postgres", "--encoding=UTF8", "--locale=C",
        "--auth=scram-sha-256", "--pwfile=init-password")
    password_path.unlink()
    run(openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
        "-keyout", "db/server.key", "-out", "db/server.crt", "-subj", "/CN=localhost",
        "-addext", "subjectAltName=IP:127.0.0.1")
    (folder / "db/server.key").chmod(0o600)
    port = free_port()
    with (folder / "db/postgresql.conf").open("a", encoding="ascii") as config:
        config.write(f"\nlisten_addresses = '127.0.0.1'\nport = {port}\nssl = on\n")
        if os.name != "nt":
            config.write("unix_socket_directories = ''\n")
    admin = f"host=127.0.0.1 port={port} dbname=postgres user=postgres password={password}"
    certificate = folder / "db/server.crt"
    try:
        run(command("pg_ctl"), "-D", "db", "-l", "postgres.log", "-w", "-t", "20", "start")
        with psycopg.connect(
            admin, sslmode="verify-full", sslrootcert=str(certificate),
            autocommit=True, connect_timeout=5,
        ) as db:
            db.execute("CREATE ROLE anon; CREATE ROLE authenticated")
            for migration in sorted((WEB.parent / "supabase/migrations").glob("*.sql")):
                db.execute(migration.read_text(encoding="utf-8-sig"))
            db.execute("ALTER SCHEMA ppadeon RENAME TO ppadeon_demo_app")
            demo_password = secrets.token_hex(20)
            db.execute(sql.SQL("CREATE ROLE ppadeon_demo_api LOGIN PASSWORD {}").format(sql.Literal(demo_password)))
            db.execute("GRANT ppadeon_api TO ppadeon_demo_api")
            dsn = f"host=127.0.0.1 port={port} dbname=postgres user=ppadeon_demo_api password={demo_password}"
            print(f"isolated PostgreSQL {db.execute('SHOW server_version').fetchone()[0]}")
            yield db, dsn, certificate
    finally:
        if (folder / "db/postmaster.pid").exists():
            run(command("pg_ctl"), "-D", "db", "-w", "-t", "20", "-m", "fast", "stop")


@contextmanager
def private_bucket(url, secret):
    name = "ppadeon-test-upload-" + secrets.token_hex(8)
    with httpx.Client(
        base_url=url.rstrip("/") + "/storage/v1/", headers={"apikey": secret},
        timeout=20, trust_env=False,
    ) as client:
        assert client.post("bucket", json={"id": name, "name": name, "public": False}).is_success

        def keys():
            response = client.post(f"object/list/{name}", json={"prefix": "", "limit": 10})
            assert response.is_success
            objects = response.json()
            assert len(objects) < 10
            return {item["name"] for item in objects}

        try:
            yield name, keys
        finally:
            owned = sorted(keys())
            if owned:
                assert all(re.fullmatch(r"[0-9a-f]{36}\.png", key) for key in owned)
                assert client.request("DELETE", f"object/{name}", json={"prefixes": owned}).is_success
            assert keys() == set()
            assert client.delete(f"bucket/{name}").is_success
            buckets = client.get("bucket")
            assert buckets.is_success and all(bucket["id"] != name for bucket in buckets.json())
            print("temporary private bucket removed")


@contextmanager
def web_process(folder, bucket, phase, *, worker=__file__):
    port = free_port()
    url = f"http://127.0.0.1:{port}"
    log = folder / f"{phase}.log"
    env = dict(
        os.environ, PYTHONPATH=str(WEB), PYTHONUTF8="1", PPA_CLOUD="0", K_SERVICE="",
        PPA_DEMO="1", PPA_DEMO_POSTGRES="1", PPA_DATA=str(folder), PPA_ENV_FILE="",
        PPA_LAN_HOSTS="", PPA_PUBLIC_URL=url,
    )
    with log.open("wb") as stream:
        process = subprocess.Popen(
            [sys.executable, worker, str(port), bucket, phase], env=env,
            cwd=WEB, stdout=stream, stderr=subprocess.STDOUT,
        )
        try:
            def ready():
                if process.poll() is not None:
                    pytest.fail(f"{phase} server exited during startup")
                try:
                    response = httpx.get(url + "/api/health", timeout=1, trust_env=False)
                    return response.status_code == 200 and response.json()["demoPostgres"]
                except httpx.TransportError:
                    return False

            until(ready)
            yield url, process, log
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=10)


def upload_worker(port, bucket, phase):
    import uvicorn
    from backend import storage

    storage.bucket_name = lambda: bucket
    if phase == "crash":
        put = storage.put

        def exit_before_insert(key, raw):
            put(key, raw)
            os._exit(79)

        storage.put = exit_before_insert
    elif phase == "first-retry":
        put_or_reuse = storage.put_or_reuse
        folder = Path(os.environ["PPA_DATA"])

        def hold_before_insert(key, raw):
            reused = put_or_reuse(key, raw)
            if reused:
                (folder / "holding-lock").touch()
                until((folder / "release-lock").exists, timeout=20)
            return reused

        storage.put_or_reuse = hold_before_insert

    from server import app

    uvicorn.run(app, host="127.0.0.1", port=int(port), access_log=False)


def upload_logs(log, event):
    marker = '{"event": "' + event + '"'
    return [
        json.loads(line[line.index(marker):])
        for line in log.read_text(encoding="utf-8").splitlines()
        if marker in line
    ]


def png(color):
    buffer = BytesIO()
    Image.new("RGB", (16, 16), color).save(buffer, "PNG")
    return buffer.getvalue()


def test_upload_crash_recovers_across_two_postgres_processes():
    pg_bin = os.getenv("PPA_TEST_POSTGRES_BIN")
    if not pg_bin:
        pytest.skip("Set PPA_TEST_POSTGRES_BIN to run the disposable PostgreSQL regression")
    url = os.environ["SUPABASE_URL"].rstrip("/")
    assert re.fullmatch(r"https://[a-z0-9-]+\.supabase\.co", url)
    with TemporaryDirectory(prefix="ppa-postgres-upload-") as directory:
        folder = Path(directory)
        with postgres_cluster(folder, Path(pg_bin).resolve(), os.environ["PPA_TEST_OPENSSL"]) as (
            db, dsn, certificate,
        ), private_bucket(url, os.environ["SUPABASE_SECRET_KEY"]) as (bucket, storage_keys):
            app_data = folder / "app"
            app_data.mkdir()
            (app_data / ".env.demo-db.json").write_text(json.dumps({"dsn": dsn}), encoding="utf-8")
            (app_data / "supabase-ca.crt").write_bytes(certificate.read_bytes())
            studio_id, brand_id = [
                db.execute(
                    "INSERT INTO ppadeon_demo_app.users(name,role) VALUES('synthetic',%s) RETURNING id", (role,),
                ).fetchone()[0]
                for role in ("studio", "brand")
            ]
            job = db.execute(
                "INSERT INTO ppadeon_demo_app.jobs(brand,studio,doc) VALUES(%s,%s,%s) RETURNING id",
                (brand_id, studio_id, json.dumps({"status": "본 촬영"})),
            ).fetchone()[0]
            token = secrets.token_hex(32)
            db.execute(
                "INSERT INTO ppadeon_demo_app.sessions(token,uid,expires) VALUES(%s,%s,%s)",
                (hashlib.sha256(token.encode()).hexdigest(), studio_id, time.time() + 900),
            )
            original = png("purple")
            request_key = secrets.token_hex(16)

            def request(server, key=request_key, image=original):
                with httpx.Client(cookies={"ppd_demo24": token}, timeout=25, trust_env=False) as client:
                    return client.post(
                        server + f"/api/upload?job={job}",
                        headers={"x-ppadeon": "web", "Idempotency-Key": key},
                        files={"file": ("synthetic.png", image)},
                    )

            def records():
                return dict(db.execute(
                    "SELECT id,content_digest FROM ppadeon_demo_app.photos WHERE owner=%s AND job=%s",
                    (studio_id, job),
                ))

            with web_process(app_data, bucket, "crash") as (server, process, log):
                with pytest.raises((httpx.ReadError, httpx.RemoteProtocolError)):
                    request(server)
                assert process.wait(timeout=10) == 79
                checkpoint, = upload_logs(log, "media_checkpoint")
                assert checkpoint["project_id"] == job
                assert checkpoint["stage"] == "storage_put"
                assert upload_logs(log, "media_request") == []
            original_key = checkpoint["photo_id"]
            assert records() == {}
            until(lambda: storage_keys() == {original_key})
            print("worker exited after Storage write: photo rows=0, objects=1")

            with (
                web_process(app_data, bucket, "first-retry") as (first, first_worker, _),
                web_process(app_data, bucket, "second-retry") as (second, second_worker, second_log),
                ThreadPoolExecutor(max_workers=2) as executor,
            ):
                assert first_worker.pid != second_worker.pid
                first_result = executor.submit(request, first)
                until((app_data / "holding-lock").exists)
                second_result = executor.submit(request, second)
                try:
                    until(lambda: db.execute(
                        "SELECT EXISTS(SELECT 1 FROM pg_locks WHERE locktype='advisory' AND NOT granted)",
                    ).fetchone()[0], timeout=4)
                    assert records() == {}
                finally:
                    (app_data / "release-lock").touch()
                expected_path = "/api/photo/" + original_key
                for result in (first_result, second_result):
                    response = result.result(timeout=25)
                    assert response.status_code == 200 and response.json() == expected_path
                assert records() == {original_key: hashlib.sha256(original).hexdigest()}
                assert storage_keys() == {original_key}
                print("overlapping retries: both HTTP 200, photo rows=1, objects=1")

                lock_id = int.from_bytes(bytes.fromhex(original_key[:16]), "big", signed=True)
                with db.transaction():
                    db.execute("SELECT pg_advisory_xact_lock(%s::bigint)", (lock_id,))
                    blocked = request(second)
                    assert blocked.status_code == 503
                until(lambda: any(
                    entry["request_id"] == blocked.headers["x-request-id"] and entry["stage"] == "db_lock"
                    for entry in upload_logs(second_log, "media_request")
                ))
                recovered = request(second)
                assert recovered.status_code == 200 and recovered.json() == expected_path
                assert storage_keys() == records().keys() == {original_key}
                print("lock timeout: HTTP 503, retry HTTP 200, photo rows=1, objects=1")

                new_image = png("green")
                following = request(first, secrets.token_hex(16), new_image)
                assert following.status_code == 200
                new_key = following.json().rsplit("/", 1)[-1]
                assert new_key != original_key
                assert records()[new_key] == hashlib.sha256(new_image).hexdigest()
                assert storage_keys() == records().keys() == {original_key, new_key}
                with httpx.Client(cookies={"ppd_demo24": token}, timeout=20, trust_env=False) as client:
                    photo = client.get(second + following.json())
                    assert photo.status_code == 200 and photo.content == new_image
                print("independent follow-up upload and download: both HTTP 200")
    assert not folder.exists()
    print("temporary PostgreSQL cluster removed")


if __name__ == "__main__":
    upload_worker(*sys.argv[1:])
