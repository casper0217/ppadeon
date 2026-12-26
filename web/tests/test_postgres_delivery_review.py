"""Opt-in review race regression using PPA_TEST_POSTGRES_BIN and PPA_TEST_OPENSSL."""

import hashlib
import json
import os
import secrets
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import httpx
import pytest

from test_postgres_upload_recovery import png, postgres_cluster, until, upload_logs, web_process


def test_last_cut_approval_wins_against_stale_resubmission():
    binaries = os.getenv("PPA_TEST_POSTGRES_BIN")
    if not binaries:
        pytest.skip("Set PPA_TEST_POSTGRES_BIN to run the disposable PostgreSQL regression")
    with TemporaryDirectory(prefix="ppa-postgres-delivery-review-") as directory:
        folder = Path(directory)
        with postgres_cluster(
            folder, Path(binaries).resolve(), os.environ["PPA_TEST_OPENSSL"],
        ) as (db, dsn, certificate):
            app_data = folder / "app"
            app_data.mkdir()
            (app_data / ".env.demo-db.json").write_text(json.dumps({"dsn": dsn}), encoding="utf-8")
            (app_data / "supabase-ca.crt").write_bytes(certificate.read_bytes())
            backing_files = app_data / "photos"
            backing_files.mkdir()
            users = {}
            tokens = {}
            for role in ("brand", "studio"):
                token = secrets.token_hex(32)
                user = db.execute(
                    "INSERT INTO ppadeon_demo_app.users(name,role) VALUES(%s,%s) RETURNING id",
                    ("Synthetic " + role, role),
                ).fetchone()[0]
                db.execute(
                    "INSERT INTO ppadeon_demo_app.sessions(token,uid,expires) VALUES(%s,%s,%s)",
                    (hashlib.sha256(token.encode()).hexdigest(), user, time.time() + 600),
                )
                users[role] = user
                tokens[role] = token

            product = "가상 제품"
            product_id = secrets.token_hex(8)
            front, side = [
                {"id": secrets.token_hex(8), "productId": product_id, "product": product,
                 "view": view, "sequence": 1}
                for view in ("정면", "측면")
            ]
            photo_keys = {label: secrets.token_hex(18) + ".png" for label in (
                "sample", "front", "rejected", "revision", "stale",
            )}
            paths = {label: "/api/photo/" + key for label, key in photo_keys.items()}
            document = {
                "status": "수정 요청",
                "criteria": "흰 배경",
                "cuts": [f"{product} · 정면 1", f"{product} · 측면 1"],
                "cutDetails": [front, side],
                "samples": [{"photo": paths["sample"], "result": "샘플 승인"}],
                "files": [
                    [{"photo": paths["front"], "result": "승인", "note": ""}],
                    [{"photo": paths["rejected"], "result": "반려", "note": "배경 잔여"}],
                ],
                "events": [{"status": "수정 요청", "note": "측면 컷 반려"}],
            }
            project = db.execute(
                "INSERT INTO ppadeon_demo_app.jobs(brand,studio,doc) VALUES(%s,%s,%s) RETURNING id",
                (users["brand"], users["studio"], json.dumps(document)),
            ).fetchone()[0]
            pictures = {label: png(color) for label, color in zip(
                photo_keys, ("white", "blue", "red", "green", "purple"), strict=True,
            )}
            for label, key in photo_keys.items():
                photo = pictures[label]
                (backing_files / key).write_bytes(photo)
                db.execute(
                    """INSERT INTO ppadeon_demo_app.photos(id,owner,job,public,content_digest)
                       VALUES(%s,%s,%s,0,%s)""",
                    (key, users["studio"], project, hashlib.sha256(photo).hexdigest()),
                )

            def read_doc():
                return db.execute("SELECT doc FROM ppadeon_demo_app.jobs WHERE id=%s", (project,)).fetchone()[0]

            def request(server, role, method, path, payload=None):
                with httpx.Client(
                    cookies={"ppd_demo24": tokens[role]}, headers={"x-ppadeon": "web"},
                    trust_env=False, timeout=15,
                ) as client:
                    return client.request(method, server + path, json=payload)

            def action(server, role, name, version, **fields):
                return request(
                    server, role, "POST", "/api/job",
                    {"id": project, "action": name, "version": version, **fields},
                )

            worker = {"worker": __file__}
            with (
                web_process(app_data, "", "brand-review", **worker) as (brand_server, brand_worker, _),
                web_process(app_data, "", "studio-delivery", **worker) as (studio_server, studio_worker, studio_log),
                ThreadPoolExecutor(max_workers=2) as pool,
            ):
                assert brand_worker.pid != studio_worker.pid
                order = request(studio_server, "studio", "GET", f"/api/jobs/{project}/work-order")
                assert order.status_code == 200
                old_revision = order.json()["revision"]
                cuts = order.json()["products"][0]["cuts"]
                assert [cut["id"] for cut in cuts if cut["needsSubmission"]] == [side["id"]]

                submitted = action(studio_server, "studio", "deliver", old_revision, photos={"1": paths["revision"]})
                assert submitted.status_code == 200
                pending = read_doc()
                assert pending["status"] == "납품 검수"
                assert len(pending["events"]) == old_revision + 1
                assert pending["files"][1][-1] == {"photo": paths["revision"], "result": "대기"}

                approval = pool.submit(action, brand_server, "brand", "pass", len(pending["events"]), index=1)
                try:
                    until((app_data / "approval-written").exists)
                    stale = pool.submit(
                        action, studio_server, "studio", "deliver", old_revision, photos={"1": paths["stale"]},
                    )
                    until(lambda: db.execute(
                        """SELECT EXISTS(SELECT 1 FROM pg_stat_activity
                           WHERE usename='ppadeon_demo_api' AND wait_event_type='Lock'
                             AND query LIKE 'SELECT * FROM jobs WHERE id=%FOR UPDATE')""",
                    ).fetchone()[0], timeout=3)
                    assert read_doc() == pending
                finally:
                    (app_data / "release-approval").touch()

                approved = approval.result(timeout=15)
                assert approved.status_code == 200 and approved.json() == project
                blocked = stale.result(timeout=15)
                assert blocked.status_code == 400
                assert "다른 작업이 저장되었습니다" in blocked.json()["detail"]
                request_id = blocked.headers["x-request-id"]
                until(lambda: any(
                    entry["request_id"] == request_id
                    and entry["stage"] == "revision_check" and entry["revision"] == old_revision
                    for entry in upload_logs(studio_log, "media_request")
                ))
                print("separate servers: approval HTTP 200, overlapping stale delivery HTTP 400")

                completed = read_doc()
                assert completed["status"] == "완료"
                assert completed["events"][:-1] == pending["events"]
                assert completed["events"][-1]["by"] == "Synthetic brand"
                assert completed["events"][-1]["status"] == "완료"
                assert completed["files"] == [
                    pending["files"][0],
                    [pending["files"][1][0], {"photo": paths["revision"], "result": "승인", "note": ""}],
                ]
                archive = request(brand_server, "brand", "GET", f"/api/jobs/{project}/approved-photos.zip")
                assert archive.status_code == 200
                assert archive.headers["content-disposition"] == f'attachment; filename="project-{project}.zip"'
                with ZipFile(BytesIO(archive.content)) as bundle:
                    assert bundle.namelist() == ["cut-01-v1.png", "cut-02-v2.png"]
                    assert bundle.read("cut-01-v1.png") == pictures["front"]
                    assert bundle.read("cut-02-v2.png") == pictures["revision"]
                assert read_doc() == completed
                print("one new approval event, cut versions [1, 2], ZIP names and bytes matched")
    assert not folder.exists()
    print("temporary PostgreSQL cluster and mock photo storage removed")


def review_worker(port, phase):
    import uvicorn
    from backend import projects, storage

    folder = Path(os.environ["PPA_DATA"])

    def get_test_photo(key):
        storage.content_type(key)
        return (folder / "photos" / key).read_bytes()

    storage.check_bucket = lambda: None
    storage.get = get_test_photo
    if phase == "brand-review":
        update_job = projects.update_job

        def hold_uncommitted_approval(body, user, db, trace):
            result = update_job(body, user, db, trace)
            if body["action"] == "pass":
                (folder / "approval-written").touch()
                until((folder / "release-approval").exists, timeout=10)
            return result

        projects.update_job = hold_uncommitted_approval

    from server import app

    uvicorn.run(app, host="127.0.0.1", port=int(port), access_log=False)


if __name__ == "__main__":
    review_worker(sys.argv[1], sys.argv[3])
