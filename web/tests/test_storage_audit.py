import json
import os
import sqlite3
import time
from contextlib import closing, contextmanager

import httpx
import pytest

from backend import cloud, storage, storage_audit


def key(index):
    return f"{index:036x}.png"


def photo(index, result):
    return {"photo": "/api/photo/" + key(index), "result": result}


def fake_catalog(path):
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript(
            """
            CREATE TABLE jobs (id INTEGER PRIMARY KEY, doc TEXT);
            CREATE TABLE photos (id TEXT PRIMARY KEY);
            """
        )
        db.executemany("INSERT INTO photos VALUES (?)", [(key(i),) for i in (1, 2, 3)])
        db.execute(
            "INSERT INTO jobs VALUES (?,?)",
            (
                21,
                json.dumps(
                    {
                        "samples": [photo(3, "샘플 승인")],
                        "files": [
                            [photo(8, "반려"), photo(2, "승인")],
                            [photo(1, "승인")],
                            [photo(4, "승인")],
                            [{"photo": "/api/photo/../../unrelated.png", "result": "승인"}],
                        ],
                    }
                ),
            ),
        )


def test_local_audit_distinguishes_missing_and_unregistered_files(tmp_path, capsys):
    db = tmp_path / "web.sqlite"
    photos = tmp_path / "photos"
    photos.mkdir()
    fake_catalog(db)
    for index in (1, 4, 5, 6):
        (photos / key(index)).write_bytes(f"synthetic {index}".encode())
    for index in (4, 5):
        old = time.time() - 3600
        os.utime(photos / key(index), (old, old))
    (photos / "photo-backup.txt").write_text("ignore", encoding="utf-8")
    before = {p.name: p.read_bytes() for p in photos.iterdir()}
    db_before = db.read_bytes()

    assert storage_audit.main(["local", "--db", str(db), "--storage-dir", str(photos)]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["scannedObjects"] == 4
    assert report["approvedWithoutFile"] == [
        {
            "jobId": 21, "kind": "sample", "cutIndex": None,
            "version": 1, "key": key(3), "hasPhotoRecord": True,
        },
        {
            "jobId": 21, "kind": "delivery", "cutIndex": 0,
            "version": 2, "key": key(2), "hasPhotoRecord": True,
        },
    ]
    assert report["fileWithoutPhotoRecord"] == [
        {"key": key(4), "hasProjectReference": True},
        {"key": key(5), "hasProjectReference": False},
    ]
    assert report["deferredObjects"] == [
        {"key": key(6), "hasProjectReference": False, "reason": "recent_object"},
    ]
    assert report["invalidApprovalReferences"] == [
        {"jobId": 21, "kind": "delivery", "cutIndex": 3, "version": 1},
    ]
    assert {p.name: p.read_bytes() for p in photos.iterdir()} == before
    assert db.read_bytes() == db_before


def test_local_audit_does_not_create_missing_database(tmp_path, capsys):
    db = tmp_path / "missing.sqlite"
    assert storage_audit.main(["local", "--db", str(db), "--storage-dir", str(tmp_path)]) == 2
    assert not db.exists()
    assert not capsys.readouterr().out


@pytest.mark.parametrize("failure", [False, True])
def test_supabase_audit_lists_all_pages_without_mutations(tmp_path, monkeypatch, capsys, failure):
    db_path = tmp_path / "web.sqlite"
    fake_catalog(db_path)
    calls = []

    @contextmanager
    def transaction(*, read_only):
        assert read_only is True
        with closing(sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True)) as db:
            db.row_factory = sqlite3.Row
            yield db

    def request(method, url, headers, **kwargs):
        assert headers["apikey"] == "synthetic-storage-key"
        calls.append((method, url.rsplit("/v1/", 1)[1]))
        if method == "GET":
            return httpx.Response(200, json={"id": storage.BUCKET, "public": False})
        assert method == "POST" and url.endswith("/object/list/" + storage.BUCKET)
        query = kwargs["json"]
        assert query["prefix"] == "" and query["sortBy"] == {"column": "name", "order": "asc"}
        if query["offset"] == 0:
            return httpx.Response(200, json=[
                {"name": key(1), "id": "mock-photo"},
                {"name": key(7), "id": None},
            ])
        assert query["offset"] == 2
        if failure:
            return httpx.Response(503, json={"message": "synthetic failure body"})
        return httpx.Response(200, json=[
            {"name": key(9), "id": "mock-orphan", "created_at": "2020-01-01T00:00:00Z"},
        ])

    monkeypatch.setattr(cloud, "CLOUD", True)
    monkeypatch.setattr(cloud, "DEMO_POSTGRES", False)
    monkeypatch.setattr(cloud, "transaction", transaction)
    monkeypatch.setattr(storage, "LIST_PAGE_SIZE", 2)
    monkeypatch.setattr(storage.httpx, "request", request)
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "synthetic-storage-key")
    monkeypatch.setenv("SUPABASE_URL", "https://example.test")

    assert storage_audit.main(["supabase"]) == (2 if failure else 1)
    output = capsys.readouterr()
    assert calls == [
        ("GET", "bucket/" + storage.BUCKET),
        ("POST", "object/list/" + storage.BUCKET),
        ("POST", "object/list/" + storage.BUCKET),
    ]
    if failure:
        assert not output.out
        assert "synthetic failure body" not in output.err
    else:
        report = json.loads(output.out)
        assert report["scannedObjects"] == 2
        assert [row["key"] for row in report["approvedWithoutFile"]] == [key(3), key(2), key(4)]
        assert [row["hasPhotoRecord"] for row in report["approvedWithoutFile"]] == [True, True, False]
        assert report["fileWithoutPhotoRecord"] == [{"key": key(9), "hasProjectReference": False}]


def test_postgres_audit_sets_read_only_before_reading(monkeypatch):
    psycopg = pytest.importorskip("psycopg")
    statements = []

    @contextmanager
    def connect(*args, **kwargs):
        assert kwargs["sslmode"] == "verify-full"

        class Connection:
            def execute(self, statement, params=()):
                statements.append(statement)

        yield Connection()

    monkeypatch.setattr(cloud, "DEMO_POSTGRES", False)
    monkeypatch.setattr(psycopg, "connect", connect)
    monkeypatch.setenv("PPA_DATABASE_URL", "unused-synthetic-dsn")
    with cloud.transaction(read_only=True) as db:
        db.execute("SELECT id FROM photos")
    assert statements[0] == "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"
    assert statements[-1] == "SELECT id FROM photos"
