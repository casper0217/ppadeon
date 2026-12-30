import asyncio
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date
from io import BytesIO
from sqlite3 import OperationalError
from tempfile import SpooledTemporaryFile
from threading import Barrier, Event, Lock
from types import SimpleNamespace
from zipfile import ZipFile

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from starlette.requests import ClientDisconnect


@pytest.fixture
def media_logs(caplog):
    logger_name = "uvicorn.error.ppadeon.media"
    caplog.set_level(logging.INFO, logger=logger_name)

    def for_request(response=None):
        records = [json.loads(record.getMessage()) for record in caplog.records if record.name == logger_name]
        if response is None:
            return records
        request_id = response.headers["x-request-id"]
        matching = [
            entry for entry in records
            if entry["request_id"] == request_id and entry["event"] == "media_request"
        ]
        assert len(matching) == 1
        return matching[0]

    return for_request


@pytest.mark.parametrize("interrupted", [False, True])
def test_storage_photo_read_closes_stream_without_caching_response_body(monkeypatch, interrupted):
    from fastapi import HTTPException

    from backend import storage

    class PhotoStream(httpx.SyncByteStream):
        closed = False

        def __iter__(self):
            yield b"photo "
            if interrupted:
                raise httpx.ReadError("synthetic read interruption")
            yield b"body"

        def close(self):
            self.closed = True

    photo = PhotoStream()
    response = httpx.Response(200, headers={"Content-Type": "image/png"}, stream=photo)
    monkeypatch.setattr(storage, "_connection", lambda: ("https://storage.example.test/", "synthetic"))
    with httpx.Client(transport=httpx.MockTransport(lambda request: response)) as client:
        monkeypatch.setattr(storage.httpx, "stream", client.stream)
        if interrupted:
            with pytest.raises(HTTPException) as error:
                storage.get("a" * 36 + ".png")
            assert error.value.status_code == 503
        else:
            assert storage.get("a" * 36 + ".png") == b"photo body"
    assert photo.closed
    with pytest.raises(httpx.ResponseNotRead):
        _ = response.content


@pytest.fixture
def delivery(tmp_path, monkeypatch):
    monkeypatch.setenv("PPA_DATA", str(tmp_path))
    monkeypatch.setenv("PPA_DEMO", "1")
    import server
    from backend import core, media, storage

    monkeypatch.setattr(core, "DATA", tmp_path)
    server.init()
    monkeypatch.setattr(media, "cloud", SimpleNamespace(remote_storage=lambda: True))
    monkeypatch.setenv("SUPABASE_URL", "https://storage.example.test")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "mock-storage-key")
    objects = {}
    faults = set()

    def storage_request(method, url, **kwargs):
        key = url.rsplit("/", 1)[-1]
        if method in faults or (method, key) in faults:
            raise httpx.ConnectError("simulated storage outage")
        if method == "POST":
            if key in objects:
                return httpx.Response(409)
            objects[key] = kwargs["content"]
            return httpx.Response(200)
        if method == "DELETE":
            for key in kwargs["json"]["prefixes"]:
                objects.pop(key, None)
            return httpx.Response(200)
        assert method == "GET"
        if key not in objects:
            return httpx.Response(404)
        return httpx.Response(
            200,
            content=objects[key],
            headers={"content-type": storage.content_type(key)},
        )

    @contextmanager
    def storage_stream(method, url, **kwargs):
        response = storage_request(method, url, **kwargs)
        try:
            yield response
        finally:
            response.close()

    monkeypatch.setattr(storage.httpx, "request", storage_request)
    monkeypatch.setattr(storage.httpx, "stream", storage_stream)
    with (
        TestClient(server.app, headers={"x-ppadeon": "web"}) as brand,
        TestClient(server.app, headers={"x-ppadeon": "web"}) as studio,
    ):
        for client, account in [(brand, 9), (studio, 1)]:
            assert (
                client.post(
                    "/api/auth", json={"mode": "demo", "id": account}
                ).status_code
                == 200
            )

        def state():
            response = brand.get("/api/state")
            assert response.status_code == 200, response.text
            return response.json()["jobs"][0]

        def upload(color, request_key=None):
            image = BytesIO()
            Image.new("RGB", (10, 10), color).save(image, "PNG")
            return studio.post(
                "/api/upload?job=1",
                files={"file": ("cut.png", image.getvalue())},
                headers={"Idempotency-Key": request_key} if request_key else None,
            )

        def act(client, action, **fields):
            version = 0 if action == "new" else len(state()["events"])
            response = client.post(
                "/api/job", json=dict(id=1, version=version, action=action, **fields)
            )
            assert response.status_code == 200, response.text
            return response

        today = str(date.today())
        dates = {"sample": today, "shoot": today, "due": today}
        act(
            brand,
            "new",
            title="납품 테스트",
            studio=1,
            budget="협의",
            criteria="흰 배경",
            products=[
                {"name": "제품 A", "views": [{"label": "정면", "count": 2}]},
                {"name": "제품 B", "views": [{"label": "후면", "count": 3}]},
            ],
            **dates,
        )
        act(
            studio,
            "quote",
            **dates,
            arrival=today,
            valid=today,
            reply=today,
            testCost=0,
            mainCost=1,
            editCost=0,
            otherCost=0,
            terms="테스트",
        )
        act(brand, "approve")
        act(brand, "send")
        act(studio, "receive")
        sample = upload("white")
        assert sample.status_code == 200
        act(studio, "sample", photo=sample.json())
        act(brand, "accept")
        act(studio, "proposeSchedule", shoot=today, due=today)
        act(brand, "confirmSchedule")
        act(studio, "start")
        yield SimpleNamespace(
            core=core,
            studio=studio,
            brand=brand,
            state=state,
            upload=upload,
            act=act,
            objects=objects,
            faults=faults,
        )


def fail_next_commit(monkeypatch, core, *, committed):
    transaction = core.transaction

    @contextmanager
    def faulty():
        monkeypatch.setattr(core, "transaction", transaction)
        with transaction() as db:
            yield db
            if not committed:
                raise OperationalError("simulated rollback before commit")
        raise OperationalError("simulated transport failure after commit")

    monkeypatch.setattr(core, "transaction", faulty)


def photo_ids(core):
    with core.transaction() as db:
        return {row["id"] for row in db.execute("SELECT id FROM photos")}


def test_upload_storage_outage_leaves_no_photo(delivery, media_logs):
    before = photo_ids(delivery.core)
    delivery.faults.add("POST")
    response = delivery.upload("blue")
    assert response.status_code == 503
    assert photo_ids(delivery.core) == delivery.objects.keys() == before
    event = media_logs(response)
    assert event["stage"] == "storage_put" and event["outcome"] == "failed"
    assert event["recovery"] == "storage_write_unconfirmed"
    assert event["project_id"] == 1 and "photo_id" in event


def test_upload_validation_uses_server_request_id_without_original_filename(delivery, media_logs):
    response = delivery.studio.post(
        "/api/upload?job=1",
        headers={"X-Request-ID": "untrusted-id"},
        files={"file": ("private-original.png", b"invalid photo")},
    )
    assert response.status_code == 400
    event = media_logs(response)
    assert event["request_id"] != "untrusted-id"
    assert event["stage"] == "photo_validation"
    assert "private-original.png" not in json.dumps(event)
    assert "photo_id" not in event


def test_failed_photo_insert_removes_stored_object(delivery, monkeypatch):
    before = photo_ids(delivery.core)
    transaction = delivery.core.transaction

    @contextmanager
    def faulty():
        monkeypatch.setattr(delivery.core, "transaction", transaction)
        with transaction() as db:
            db.execute("""
                CREATE TEMP TRIGGER fail_photo_insert BEFORE INSERT ON photos
                BEGIN SELECT RAISE(ABORT, 'simulated insert failure'); END
                """)
            yield db

    monkeypatch.setattr(delivery.core, "transaction", faulty)
    with pytest.raises(delivery.core.sqlite3.IntegrityError):
        delivery.upload("blue")
    assert photo_ids(delivery.core) == delivery.objects.keys() == before


def test_upload_retry_reuses_object_left_before_photo_insert(delivery, monkeypatch, media_logs):
    from fastapi import HTTPException

    from backend import storage

    def leave_object(key, raw):
        storage.put(key, raw)
        raise HTTPException(503, "simulated interrupted upload")

    before = photo_ids(delivery.core)
    request_key = "a" * 32
    with monkeypatch.context() as scoped:
        scoped.setattr(storage, "put_or_reuse", leave_object)
        interrupted = delivery.upload("blue", request_key)

    assert interrupted.status_code == 503
    orphan, = delivery.objects.keys() - before
    assert photo_ids(delivery.core) == before
    checkpoint, = [
        event for event in media_logs()
        if event["event"] == "media_checkpoint"
        and event["request_id"] == interrupted.headers["x-request-id"]
    ]
    assert checkpoint["photo_id"] == orphan
    assert checkpoint["stage"] == "storage_put" and checkpoint["project_id"] == 1

    retry = delivery.upload("blue", request_key)
    replay = delivery.upload("blue", request_key)
    assert retry.status_code == replay.status_code == 200
    assert retry.json() == replay.json() == "/api/photo/" + orphan
    assert photo_ids(delivery.core) == delivery.objects.keys() == before | {orphan}
    assert media_logs(retry)["recovery"] == "stored_object_reused"
    assert media_logs(replay)["recovery"] == "idempotent_replay"
    assert media_logs(retry)["request_id"] != checkpoint["request_id"]


@pytest.mark.parametrize("committed", [False, True])
def test_upload_commit_failure_reconciles_object(delivery, monkeypatch, committed, media_logs):
    before = photo_ids(delivery.core)
    fail_next_commit(monkeypatch, delivery.core, committed=committed)
    response = delivery.upload("blue")
    assert response.status_code == (200 if committed else 503)
    expected = before | {response.json().rsplit("/", 1)[-1]} if committed else before
    assert photo_ids(delivery.core) == delivery.objects.keys() == expected
    event = media_logs(response)
    assert event["stage"] == "db_commit"
    assert event["recovery"] == ("commit_confirmed" if committed else "object_removed")
    assert event["outcome"] == ("recovered" if committed else "failed")
    if committed:
        assert delivery.studio.get(response.json()).status_code == 200


def test_five_cut_delivery_recovers_and_downloads_final_archive(delivery, monkeypatch, media_logs):
    def uploaded(color):
        response = delivery.upload(color)
        assert response.status_code == 200, response.text
        assert media_logs(response)["photo_id"] == response.json().rsplit("/", 1)[-1]
        return response.json()

    original = [
        uploaded(color) for color in ["blue", "red", "black", "purple", "orange"]
    ]
    with delivery.core.transaction() as db:
        db.execute(
            "UPDATE photos SET content_digest=NULL WHERE id=?",
            (original[0].split("/")[-1],),
        )
    before = delivery.state()
    payload = {
        "id": 1,
        "action": "deliver",
        "version": len(before["events"]),
        "photos": {str(i): photo for i, photo in enumerate(original)},
    }
    delivery.faults.add("GET")
    digest_failed = delivery.studio.post("/api/job", json=payload)
    assert digest_failed.status_code == 503
    assert media_logs(digest_failed)["stage"] == "storage_get"
    assert delivery.state() == before
    delivery.faults.clear()
    fail_next_commit(monkeypatch, delivery.core, committed=False)
    commit_failed = delivery.studio.post("/api/job", json=payload)
    assert commit_failed.status_code == 503
    assert media_logs(commit_failed)["stage"] == "db_commit"
    assert delivery.state() == before
    accepted = delivery.studio.post("/api/job", json=payload)
    assert accepted.status_code == 200
    assert media_logs(accepted)["photo_links"] == [
        {
            "cut_index": index,
            "cut_id": before["cutDetails"][index]["id"],
            "photo_id": path.rsplit("/", 1)[-1],
        }
        for index, path in enumerate(original)
    ]

    for index in range(4):
        delivery.act(delivery.brand, "pass", index=index)
    delivery.act(delivery.brand, "reject", index=4, note="다시 촬영")
    before = delivery.state()
    revised = uploaded("green")
    duplicate = uploaded("blue")
    invalid_rework = delivery.studio.post(
        "/api/job",
        json={**payload, "version": len(before["events"]), "photos": {"4": duplicate}},
    )
    assert invalid_rework.status_code == 400
    assert before["cuts"][0] in invalid_rework.json()["detail"]
    assert delivery.state() == before
    payload.update(version=len(before["events"]), photos={"4": revised})
    fail_next_commit(monkeypatch, delivery.core, committed=True)
    assert delivery.studio.post("/api/job", json=payload).status_code == 503
    assert delivery.studio.post("/api/job", json=payload).status_code == 200
    after = delivery.state()
    assert len(after["events"]) == len(before["events"]) + 1
    assert after["files"][:4] == before["files"][:4]
    assert [len(versions) for versions in after["files"]] == [1, 1, 1, 1, 2]

    approval = {"id": 1, "action": "pass", "version": len(after["events"]), "index": 4}
    fail_next_commit(monkeypatch, delivery.core, committed=True)
    assert delivery.brand.post("/api/job", json=approval).status_code == 503
    assert delivery.brand.post("/api/job", json=approval).status_code == 200
    completed = delivery.state()
    assert completed["status"] == "완료"
    assert len(completed["events"]) == len(after["events"]) + 1

    url = "/api/jobs/1/approved-photos.zip"
    revised_key = revised.split("/")[-1]
    with delivery.core.transaction() as db:
        row = db.execute("SELECT * FROM photos WHERE id=?", (revised_key,)).fetchone()
        db.execute("DELETE FROM photos WHERE id=?", (revised_key,))
    missing_record = delivery.brand.get(url)
    assert missing_record.status_code == 404
    assert media_logs(missing_record)["stage"] == "approval_record"
    assert media_logs(missing_record)["photo_id"] == revised_key
    with delivery.core.transaction() as db:
        db.execute("INSERT INTO photos (id,owner,job,public,content_digest) VALUES(?,?,?,?,?)", tuple(row))

    with delivery.core.transaction() as db:
        saved_doc = db.execute("SELECT doc FROM jobs WHERE id=1").fetchone()["doc"]
        invalid = json.loads(saved_doc)
        invalid["files"][4][-1].pop("photo")
        db.execute("UPDATE jobs SET doc=? WHERE id=1", (json.dumps(invalid),))
    invalid_reference = delivery.brand.get(url)
    assert invalid_reference.status_code == 404
    assert media_logs(invalid_reference)["stage"] == "approval_reference"
    assert media_logs(invalid_reference)["cut_index"] == 4
    with delivery.core.transaction() as db:
        db.execute("UPDATE jobs SET doc=? WHERE id=1", (saved_doc,))

    from backend import media

    def full_temp_disk(*args, **kwargs):
        raise OSError("simulated temporary disk failure")

    with monkeypatch.context() as fault:
        fault.setattr(media, "SpooledTemporaryFile", full_temp_disk)
        unavailable_zip = delivery.brand.get(url)
    assert unavailable_zip.status_code == 503
    assert "content-disposition" not in unavailable_zip.headers
    assert media_logs(unavailable_zip)["stage"] == "zip_build"
    assert delivery.state() == completed

    # Recover the exact approved object from a synthetic backup.
    backup = delivery.objects.pop(revised_key)
    missing_object = delivery.brand.get(url)
    assert missing_object.status_code == 404
    assert "content-disposition" not in missing_object.headers
    missing_event = media_logs(missing_object)
    assert missing_event["stage"] == "storage_get"
    assert missing_event["photo_id"] == revised_key
    assert missing_event["cut_version"] == 2
    assert delivery.state() == completed
    delivery.objects[revised_key] = backup

    delivery.faults.add(("GET", revised_key))
    failed = delivery.brand.get(url)
    assert failed.status_code == 503
    assert "content-disposition" not in failed.headers
    assert failed.headers["content-type"].startswith("application/json")
    assert not failed.content.startswith(b"PK")
    failure = media_logs(failed)
    assert failure["operation"] == "approved_zip"
    assert failure["stage"] == "storage_get"
    assert failure["photo_id"] == revised_key
    assert failure["cut_id"] == completed["cutDetails"][4]["id"]
    assert failure["cut_index"] == 4 and failure["cut_version"] == 2
    delivery.faults.clear()
    archive = delivery.brand.get(url)
    assert archive.status_code == 200
    assert media_logs(archive)["outcome"] == "sent"
    assert media_logs(archive)["body_bytes_sent"] == len(archive.content)
    names = [f"cut-{i:02d}-v1.png" for i in range(1, 5)] + ["cut-05-v2.png"]
    with ZipFile(BytesIO(archive.content)) as bundle:
        assert bundle.namelist() == names
        assert [bundle.read(name) for name in names] == [
            delivery.objects[photo.split("/")[-1]] for photo in [*original[:4], revised]
        ]
    assert delivery.state() == completed



def test_local_photo_returns_recoverable_error_when_file_is_missing(delivery, monkeypatch):
    from backend import cloud, media

    monkeypatch.setattr(media, "cloud", cloud)
    response = delivery.upload("cyan")
    assert response.status_code == 200
    path = response.json()
    file = delivery.core.DATA / path.rsplit("/", 1)[-1]
    raw = file.read_bytes()
    file.unlink()
    previous = delivery.state()
    missing = delivery.studio.get(path)
    assert missing.status_code == 404
    assert missing.json()["detail"] == "사진을 찾을 수 없습니다."
    assert delivery.state() == previous
    file.write_bytes(raw)
    assert delivery.studio.get(path).content == raw


def test_new_job_retry_after_commit_creates_one_job(delivery, monkeypatch):
    today = str(date.today())
    payload = {
        "action": "new", "title": "응답 유실 가상 의뢰", "studio": 1,
        "criteria": "흰색", "budget": "협의", "cuts": "정면",
        "sample": today, "shoot": today, "due": today, "requestId": "b" * 32,
    }
    fail_next_commit(monkeypatch, delivery.core, committed=True)
    assert delivery.brand.post("/api/job", json=payload).status_code == 503
    retry = delivery.brand.post("/api/job", json=payload)
    assert retry.status_code == 200
    assert delivery.brand.post("/api/job", json=payload).json() == retry.json()
    changed = delivery.brand.post("/api/job", json={**payload, "title": "다른 의뢰"})
    assert changed.status_code == 409
    jobs = delivery.brand.get("/api/state").json()["jobs"]
    matches = [job for job in jobs if job["title"] == payload["title"]]
    assert [job["id"] for job in matches] == [retry.json()]
    assert len(matches[0]["events"]) == 1
    assert "creationRequestId" not in matches[0] and "creationDigest" not in matches[0]
    bad_version = delivery.studio.post(
        "/api/job",
        json={"id": retry.json(), "action": "decline", "version": True, "note": "테스트"},
    )
    assert bad_version.status_code == 400
    assert delivery.brand.get("/api/state").json()["jobs"] == jobs


def test_review_and_concurrent_wrong_stage_delivery_keep_approved_archive(delivery):
    paths = {str(i): delivery.upload(color).json() for i, color in enumerate(
        ["blue", "red", "black", "purple", "orange"],
    )}
    delivery.act(delivery.studio, "deliver", photos=paths)
    for index in range(4):
        delivery.act(delivery.brand, "pass", index=index)
    waiting = delivery.state()
    version = len(waiting["events"])
    replacement = delivery.upload("green").json()
    gate = Barrier(2, timeout=5)

    def send(session, action, **fields):
        gate.wait()
        return session.post("/api/job", json={"id": 1, "action": action, "version": version, **fields})

    with ThreadPoolExecutor(max_workers=2) as workers:
        approve = workers.submit(send, delivery.brand, "pass", index=4)
        deliver = workers.submit(send, delivery.studio, "deliver", photos={"4": replacement})
        assert approve.result(timeout=10).status_code == 200
        assert deliver.result(timeout=10).status_code in (400, 403)

    completed = delivery.state()
    assert completed["status"] == "완료"
    assert len(completed["events"]) == version + 1
    assert completed["files"][4] == [{"photo": paths["4"], "result": "승인", "note": ""}]
    archive = delivery.brand.get("/api/jobs/1/approved-photos.zip")
    assert archive.status_code == 200
    with ZipFile(BytesIO(archive.content)) as bundle:
        assert bundle.read("cut-05-v1.png") == delivery.objects[paths["4"].rsplit("/", 1)[-1]]


def test_zip_storage_limits_overlap_across_requests(monkeypatch):
    from backend import media
    from backend.media_trace import MediaTrace

    lock = Lock()
    full_pool = Barrier(8, timeout=5)
    active = peak = started = 0
    per_request = [0] * 5
    per_request_peak = [0] * 5

    def read(key):
        nonlocal active, peak, started
        request = int(key.split("-")[0])
        with lock:
            active += 1
            started += 1
            peak = max(peak, active)
            per_request[request] += 1
            per_request_peak[request] = max(per_request_peak[request], per_request[request])
            first_batch = started <= 8
        try:
            if first_batch:
                full_pool.wait()
            return key.encode()
        finally:
            with lock:
                active -= 1
                per_request[request] -= 1

    def build(request):
        photos = [(f"{request}-{i}", f"cut-{i}.png") for i in range(4)]
        output = BytesIO()
        with ZipFile(output, "w") as archive:
            media.write_remote_zip(
                archive, photos, {"files": [[{}]] * 4}, MediaTrace("approved_zip")
            )
        with ZipFile(output) as archive:
            assert archive.namelist() == [name for _, name in photos]
            assert [archive.read(name) for _, name in photos] == [
                key.encode() for key, _ in photos
            ]

    monkeypatch.setattr(media.storage, "get", read)
    with ThreadPoolExecutor(5) as requests:
        list(requests.map(build, range(5)))
    assert peak == 8
    assert max(per_request_peak) == 2


def test_zip_starts_next_read_while_previous_read_is_pending(monkeypatch):
    from backend import media
    from backend.media_trace import MediaTrace

    third_started = Event()
    written = []

    def read(key):
        if key == "second":
            assert third_started.wait(timeout=5)
        if key == "third":
            assert written == ["first"]
            third_started.set()
        return key.encode()

    class Archive:
        def writestr(self, filename, raw):
            assert raw == filename.encode()
            written.append(filename)

    monkeypatch.setattr(media.storage, "get", read)
    photos = [(name, name) for name in ("first", "second", "third")]
    media.write_remote_zip(
        Archive(), photos, {"files": [[{}]] * 3}, MediaTrace("approved_zip")
    )
    assert written == ["first", "second", "third"]


def test_interrupted_zip_closes_temporary_buffer_and_logs_failure(media_logs):
    from backend.media import ApprovedZipResponse
    from backend.media_trace import MediaTraceMiddleware

    output = SpooledTemporaryFile(max_size=1)
    output.write(b"fake archive bytes")
    output.seek(0)
    response = ApprovedZipResponse(output, 1)

    async def send(message):
        if message["type"] == "http.response.body":
            raise OSError("simulated client disconnect")
        assert any(key == b"x-request-id" for key, _ in message["headers"])

    async def receive():
        return {"type": "http.request", "body": b""}

    app = MediaTraceMiddleware(response)
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/api/jobs/1/approved-photos.zip",
        "asgi": {"spec_version": "2.4"},
    }
    with pytest.raises(ClientDisconnect):
        asyncio.run(app(scope, receive, send))
    assert output.closed
    event, = media_logs()
    assert event["stage"] == "zip_stream" and event["outcome"] == "interrupted"
    assert event["status"] == 200 and event["body_bytes_sent"] == 0
