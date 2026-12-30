"""Set PPA_TEST_ZIP_SOCKET=1; PPA_TEST_ZIP_SUPABASE=1 adds a real temporary bucket."""

import asyncio
import hashlib
import json
import logging
import os
import re
import socket
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing
from io import BytesIO
from pathlib import Path
from tempfile import SpooledTemporaryFile, TemporaryDirectory
from threading import Barrier, Event, Lock, Thread
from types import SimpleNamespace
from zipfile import ZipFile

import httpx
import pytest
from PIL import Image


def wait_until(predicate, timeout=8):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.01)
    pytest.fail("Timed out waiting for the download or cleanup")


def test_five_socket_downloads_keep_limits_and_close_spools_after_cancel(monkeypatch, caplog):
    if os.getenv("PPA_TEST_ZIP_SOCKET") != "1":
        pytest.skip("Set PPA_TEST_ZIP_SOCKET=1 to run the loopback download regression")

    import uvicorn

    caplog.set_level(logging.INFO, logger="uvicorn.error.ppadeon.media")
    with ExitStack() as resources:
        directory = resources.enter_context(TemporaryDirectory(prefix="ppa-zip-cancellation-"))
        root = Path(directory)
        monkeypatch.setenv("PPA_DATA", directory)
        monkeypatch.setenv("PPA_DEMO", "1")
        monkeypatch.setenv("PPA_DEMO_POSTGRES", "0")
        monkeypatch.setenv("PPA_CLOUD", "0")
        monkeypatch.setenv("K_SERVICE", "")

        import server
        from backend import core, media

        assert not core.cloud.postgres()
        zip_temp = root / "zip"
        zip_temp.mkdir()
        monkeypatch.setattr(core, "DATA", root)
        core.init()
        monkeypatch.setattr(media, "cloud", SimpleNamespace(remote_storage=lambda: True))
        token = "zip-cancellation-synthetic-session"
        initial_projects = range(1, 6)
        projects = range(1, 7)
        images = []
        for color in ("red", "green", "blue", "orange"):
            buffer = BytesIO()
            Image.new("RGB", (960, 840), color).save(buffer, "PNG", compress_level=0)
            images.append(buffer.getvalue())
        assert sum(map(len, images)) > 8 * 1024 * 1024
        fetch_remote = media.storage.get
        remote_keys = {}
        if os.getenv("PPA_TEST_ZIP_SUPABASE") == "1":
            from test_postgres_upload_recovery import private_bucket

            storage_url = os.environ["SUPABASE_URL"].rstrip("/")
            assert re.fullmatch(r"https://[a-z0-9-]+\.supabase\.co", storage_url)
            bucket, _ = resources.enter_context(private_bucket(storage_url, os.environ["SUPABASE_SECRET_KEY"]))
            monkeypatch.setattr(media.storage, "bucket_name", lambda: bucket)
            for index, raw in enumerate(images, start=1):
                key = f"{index:036x}.png"
                media.storage.put(key, raw)
                remote_keys[index] = key

        storage = {}
        completed = {}
        with core.transaction() as db:
            db.execute("INSERT INTO users(id,name,role) VALUES(1001,'Synthetic brand','brand')")
            db.execute(
                "INSERT INTO sessions(token,uid,expires) VALUES(?,1001,?)",
                (hashlib.sha256(token.encode()).hexdigest(), time.time() + 600),
            )
            for project in projects:
                doc = {"status": "완료", "cuts": [], "files": [], "events": [{"status": "완료"}]}
                for index, raw in enumerate(images, start=1):
                    key = f"{project:018x}{index:018x}.png"
                    storage[key] = (project, index, raw)
                    doc["cuts"].append(f"컷 {index}")
                    doc["files"].append([{"photo": "/api/photo/" + key, "result": "승인"}])
                    db.execute("INSERT INTO photos(id,owner,job,public) VALUES(?,1002,?,0)", (key, project))
                db.execute("INSERT INTO jobs(id,brand,studio,doc) VALUES(?,1001,1002,?)", (project, core.encode(doc)))
                completed[project] = doc

        lock = Lock()
        initial_arrivals = set()
        all_initial_arrived = Event()
        first_read_wave = Barrier(8, timeout=8)
        active = Counter()
        per_request_peak = Counter()
        total_peak = 0
        started = 0
        spools = {}
        files_on_disk = {}
        transport_paused = Event()

        def read_photo(key):
            nonlocal total_peak, started
            project, index, content = storage[key]
            with lock:
                active[project] += 1
                started += 1
                first_wave = started <= 8
                per_request_peak[project] = max(per_request_peak[project], active[project])
                total_peak = max(total_peak, active.total())
            try:
                if first_wave:
                    assert all_initial_arrived.wait(timeout=8)
                    first_read_wave.wait()
                if remote_keys:
                    return fetch_remote(remote_keys[index])
                time.sleep(0.02)
                return content
            finally:
                with lock:
                    active[project] -= 1

        class TrackedSpool(SpooledTemporaryFile):
            def rollover(self):
                super().rollover()
                name = self.name
                self.rolled_path = Path(name) if isinstance(name, str) else None

            def close(self):
                was_open = not self.closed
                super().close()
                if was_open:
                    self.closed_at = time.monotonic()

        def make_spool(*args, **kwargs):
            return TrackedSpool(*args, **kwargs, dir=zip_temp)

        def track_response(self, output, project):
            with lock:
                spools[project] = output
                files_on_disk[project] = output.rolled_path
                if output.rolled_path is not None:
                    assert output.rolled_path.is_file()
            original_response_init(self, output, project)

        original_response_init = media.ApprovedZipResponse.__init__
        monkeypatch.setattr(media.storage, "get", read_photo)
        monkeypatch.setattr(media, "SpooledTemporaryFile", make_spool)
        monkeypatch.setattr(media.ApprovedZipResponse, "__init__", track_response)

        async def app(scope, receive, send):
            path = scope.get("path", "")
            if not path.endswith("/approved-photos.zip"):
                return await server.app(scope, receive, send)
            project = int(path.split("/")[3])
            if project in initial_projects:
                initial_arrivals.add(project)
                if len(initial_arrivals) == len(initial_projects):
                    all_initial_arrived.set()
            chunks = 0

            async def pace_cancelled_download(message):
                nonlocal chunks
                if project == 1 and message["type"] == "http.response.body" and message.get("body"):
                    chunks += 1
                    if chunks == 2:
                        transport_paused.set()
                        await asyncio.sleep(6)
                await send(message)

            return await server.app(scope, receive, pace_cancelled_download)

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            url = f"http://127.0.0.1:{listener.getsockname()[1]}"
            live = uvicorn.Server(uvicorn.Config(
                app, http="h11", ws="none", access_log=False, log_config=None, timeout_graceful_shutdown=4,
            ))
            thread = Thread(target=live.run, kwargs={"sockets": [listener]}, daemon=True)
            thread.start()
            try:
                wait_until(lambda: live.started)
                gate = Barrier(len(initial_projects), timeout=8)

                def download(project):
                    with httpx.Client(
                        timeout=30, trust_env=False, cookies={core.COOKIE: token},
                    ) as client:
                        if project in initial_projects:
                            gate.wait()
                        with client.stream("GET", f"{url}/api/jobs/{project}/approved-photos.zip") as response:
                            assert response.status_code == 200, response.status_code
                            request_id = response.headers["x-request-id"]
                            assert response.headers["content-disposition"] == (
                                f'attachment; filename="project-{project}.zip"'
                            )
                            if project == 1:
                                with closing(response.iter_raw()) as chunks:
                                    first = next(chunks)
                                    assert first.startswith(b"PK") and transport_paused.wait(timeout=4)
                                    assert spools[project]._rolled and not spools[project].closed
                                    cancelled_at = time.monotonic()
                                return request_id, len(first), cancelled_at
                            return request_id, response.read()

                with ThreadPoolExecutor(max_workers=len(initial_projects)) as clients:
                    requests = {project: clients.submit(download, project) for project in initial_projects}
                    abort_id, first_size, cancelled_at = requests[1].result(timeout=40)
                    wait_until(lambda: hasattr(spools[1], "closed_at"), timeout=4)
                    close_time_ms = round((spools[1].closed_at - cancelled_at) * 1000)
                    if files_on_disk[1] is not None:
                        assert not files_on_disk[1].exists()
                    successful = [requests[p].result(timeout=40) for p in range(2, 6)]
                successful.append(download(6))

                for _, content in successful:
                    with ZipFile(BytesIO(content)) as archive:
                        assert archive.namelist() == [f"cut-{i:02d}-v1.png" for i in range(1, 5)]
                        assert [archive.read(name) for name in archive.namelist()] == images
                wait_until(lambda: len(spools) == 6 and all(spool.closed for spool in spools.values()))
                assert all(spool._rolled for spool in spools.values())
                assert not list(zip_temp.iterdir())
                assert active.total() == 0
                assert total_peak == 8
                assert max(per_request_peak.values()) == 2
                assert all(1 <= per_request_peak[p] <= 2 for p in projects)
                with core.transaction() as db:
                    assert {row["id"]: core.decode(row["doc"]) for row in db.execute(
                        "SELECT id,doc FROM jobs",
                    )} == completed

                logs = {
                    entry["request_id"]: entry for entry in (
                        json.loads(record.getMessage()) for record in caplog.records
                        if record.name == "uvicorn.error.ppadeon.media" and '"operation": "approved_zip"' in record.getMessage()
                    )
                }
                interrupted = logs[abort_id]
                assert interrupted["outcome"] == "interrupted"
                assert first_size <= interrupted["body_bytes_sent"] < len(successful[0][1])
                for request_id, content in successful:
                    assert logs[request_id]["outcome"] == "sent"
                    assert logs[request_id]["body_bytes_sent"] == len(content)
                print(f"Storage: {'temporary Supabase bucket' if remote_keys else 'controlled mock'}")
                print(f"5 overlapping requests; 1 cancelled after {first_size} received bytes; 4 full ZIPs and 1 follow-up verified")
                print(f"Storage reads per project: {dict(sorted(per_request_peak.items()))}; process peak: {total_peak}")
                print(f"Disk-backed ZIP buffers: {len(spools)} created, {sum(spool.closed for spool in spools.values())} closed; temporary files: 0")
                print(f"Cancelled buffer closed in {close_time_ms} ms; full ZIP size: {len(successful[0][1])} bytes")
            finally:
                live.should_exit = True
                thread.join(timeout=12)
                assert not thread.is_alive()
    assert not root.exists()
