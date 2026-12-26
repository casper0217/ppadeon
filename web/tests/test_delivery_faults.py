from contextlib import contextmanager
from datetime import date
from io import BytesIO
from sqlite3 import OperationalError
from types import SimpleNamespace
from zipfile import ZipFile

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image


@pytest.fixture
def delivery(tmp_path, monkeypatch):
    monkeypatch.setenv("PPA_DATA", str(tmp_path))
    monkeypatch.setenv("PPA_DEMO", "1")
    import server
    from backend import core, media, storage

    monkeypatch.setattr(core, "DATA", tmp_path)
    server.init()
    monkeypatch.setattr(media, "cloud", SimpleNamespace(postgres=lambda: True))
    monkeypatch.setenv("SUPABASE_URL", "https://storage.example.test")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "mock-storage-key")
    objects = {}
    faults = set()

    def storage_request(method, url, **kwargs):
        key = url.rsplit("/", 1)[-1]
        if method in faults or (method, key) in faults:
            raise httpx.ConnectError("simulated storage outage")
        if method == "POST":
            assert key not in objects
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

    monkeypatch.setattr(storage.httpx, "request", storage_request)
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

        def upload(color):
            image = BytesIO()
            Image.new("RGB", (10, 10), color).save(image, "PNG")
            return studio.post(
                "/api/upload?job=1", files={"file": ("cut.png", image.getvalue())}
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
            cuts="A,B,C,D,E",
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


def test_upload_storage_outage_leaves_no_photo(delivery):
    before = photo_ids(delivery.core)
    delivery.faults.add("POST")
    assert delivery.upload("blue").status_code == 503
    assert photo_ids(delivery.core) == delivery.objects.keys() == before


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


@pytest.mark.parametrize("committed", [False, True])
def test_upload_commit_failure_reconciles_object(delivery, monkeypatch, committed):
    before = photo_ids(delivery.core)
    fail_next_commit(monkeypatch, delivery.core, committed=committed)
    response = delivery.upload("blue")
    assert response.status_code == (200 if committed else 503)
    expected = before | {response.json().rsplit("/", 1)[-1]} if committed else before
    assert photo_ids(delivery.core) == delivery.objects.keys() == expected
    if committed:
        assert delivery.studio.get(response.json()).status_code == 200


def test_five_cut_delivery_recovers_and_downloads_final_archive(delivery, monkeypatch):
    def uploaded(color):
        response = delivery.upload(color)
        assert response.status_code == 200, response.text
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
    assert delivery.studio.post("/api/job", json=payload).status_code == 503
    assert delivery.state() == before
    delivery.faults.clear()
    fail_next_commit(monkeypatch, delivery.core, committed=False)
    assert delivery.studio.post("/api/job", json=payload).status_code == 503
    assert delivery.state() == before
    assert delivery.studio.post("/api/job", json=payload).status_code == 200

    for index in range(4):
        delivery.act(delivery.brand, "pass", index=index)
    delivery.act(delivery.brand, "reject", index=4, note="다시 촬영")
    before = delivery.state()
    revised = uploaded("green")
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
    delivery.faults.add(("GET", revised.split("/")[-1]))
    failed = delivery.brand.get(url)
    assert failed.status_code == 503
    assert "content-disposition" not in failed.headers
    delivery.faults.clear()
    archive = delivery.brand.get(url)
    assert archive.status_code == 200
    names = [f"cut-{i:02d}-v1.png" for i in range(1, 5)] + ["cut-05-v2.png"]
    with ZipFile(BytesIO(archive.content)) as bundle:
        assert bundle.namelist() == names
        assert [bundle.read(name) for name in names] == [
            delivery.objects[photo.split("/")[-1]] for photo in [*original[:4], revised]
        ]
    assert delivery.state() == completed
