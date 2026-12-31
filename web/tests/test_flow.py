from contextlib import closing
from datetime import date
from io import BytesIO
from sqlite3 import connect
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient
from PIL import Image


@pytest.mark.parametrize("structured_cuts", [False, True])
def test_workflow(tmp_path, monkeypatch, structured_cuts):
    monkeypatch.setenv("PPA_DATA", str(tmp_path))
    monkeypatch.setenv("PPA_DEMO", "1")
    if not structured_cuts:
        with closing(connect(tmp_path / "web.sqlite")) as db, db:
            db.execute(
                "CREATE TABLE photos(id TEXT PRIMARY KEY, owner INTEGER, job INTEGER, public INTEGER)"
            )
            db.execute("INSERT INTO photos VALUES ('legacy',1,0,0)")
    import server
    from backend import core

    monkeypatch.setattr(core, "DATA", tmp_path)
    server.init()
    if not structured_cuts:
        with closing(core.connect()) as db:
            old_row = db.execute("SELECT owner,content_digest FROM photos WHERE id='legacy'").fetchone()
            assert tuple(old_row) == (1, None)

    def client(i=None):
        c = TestClient(server.app, headers={"x-ppadeon": "web"})
        if i:
            assert (
                c.post("/api/auth", json={"mode": "demo", "id": i}).status_code == 200
            )
        return c

    b, s, a, x = map(client, [9, 1, 10, 2])
    today = str(date.today())
    dates = {k: today for k in ["sample", "shoot", "due"]}

    def post(c, action, code=200, **kw):
        jobs = c.get("/api/state").json()["jobs"]
        resp = c.post(
            "/api/job",
            json=dict(
                action=action, id=1, version=len(jobs[0]["events"]) if jobs else 0, **kw
            ),
        )
        assert resp.status_code == code, resp.text

    def upload(color="white"):
        buf = BytesIO()
        Image.new("RGB", (10, 10), color).save(buf, "PNG")
        r = s.post("/api/upload?job=1", files={"file": ("test.png", buf.getvalue())})
        assert r.status_code == 200, r.text
        return r.json()

    def toggle(state, user_id=9):
        assert (
            a.post(
                "/api/toggle", json={"id": user_id, "active": state, "reason": "test"}
            ).status_code
            == 200
        )

    cut_input = {"cuts": "A,B"}
    if structured_cuts:
        cut_input = {
            "products": [
                {"name": "샘플 A", "views": [{"label": "정면", "count": 1}]},
                {"name": "샘플 B", "views": [{"label": "디테일", "count": 1}]},
            ]
        }
    for invalid in ("", 0, "00", "1000000000", "협의", " 1200", "-100", "12.5", "1e4", "50,000원", "1" * 51, True, 2.5):
        post(b, "new", 400, title="브랜드", studio=1, budget=invalid, criteria="white", **cut_input, **dates)
    post(
        b,
        "new",
        title="캠페인",
        studio=1,
        budget=500000 if structured_cuts else "500000",
        criteria="white",
        returnItem=True,
        **cut_input,
        **dates,
    )
    work_order = "/api/jobs/1/work-order"
    assert s.get(work_order).status_code == 409
    assert x.get(work_order).status_code == 404
    for account in (b, a, client()):
        assert account.get(work_order).status_code == 403
    post(x, "quote", 403)
    q = dict(
        **dates,
        arrival=today,
        reply=today,
        testCost=1,
        mainCost=2,
        editCost=3,
        otherCost=0,
        terms="terms",
    )
    post(s, "quote", 400, **{**q, "otherCost": 5000})
    post(s, "quote", **{**q, "otherCost": 5000, "otherReason": "합성"})
    post(b, "change", note="변경")
    post(s, "quote", **q)
    stored = b.get("/api/state").json()["jobs"][0]
    assert stored["budget"] == "500000"
    assert "valid" not in stored["quotes"][-1]
    if not structured_cuts:
        # Previously issued quotes also remain approvable after their old expiry date.
        with closing(core.connect()) as db, db:
            old = core.decode(db.execute("SELECT doc FROM jobs WHERE id=1").fetchone()["doc"])
            old["quotes"][-1]["valid"] = "2000-01-01"
            db.execute("UPDATE jobs SET doc=? WHERE id=1", (core.encode(old),))
    post(b, "approve")
    post(b, "send")
    post(s, "receive")
    post(s, "start", 403)
    p = upload()
    assert b.get(p).status_code == 403
    post(s, "sample", photo=p)
    assert b.get(p).status_code == 200
    assert a.get(p).status_code == x.get(p).status_code == 403
    post(b, "retry", note="다시")
    approved_sample = upload()
    post(s, "sample", photo=approved_sample)
    toggle(1)
    post(b, "accept", 403)
    toggle(0)
    post(b, "accept")
    assert s.get(work_order).status_code == 409
    post(s, "start", 403)
    post(b, "proposeSchedule", 403, shoot=today, due=today)
    post(s, "proposeSchedule", 400, shoot="2099-12-31", due=today)
    post(s, "proposeSchedule", shoot=today, due=today)
    post(s, "confirmSchedule", 403)
    post(b, "changeSchedule", note="일정 조정")
    post(s, "proposeSchedule", shoot=today, due=today)
    post(b, "confirmSchedule")
    post(s, "start")
    response = s.get(work_order)
    delivery_check = "/api/jobs/1/delivery-check"
    if structured_cuts:
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        order = response.json()
        job = s.get("/api/state").json()["jobs"][0]
        assert order["projectId"] == 1 and order["schemaVersion"] == 1
        assert order["revision"] == len(job["events"]) and order["stage"] == "main"
        assert order["approvedSample"] == {
            "id": approved_sample.split("/")[-1],
            "version": 2,
        }
        assert order["criteria"] == {"notes": "white", "preserveOriginal": True}
        assert [product["id"] for product in order["products"]] == [
            cut["productId"] for cut in job["cutDetails"]
        ]
        cuts = [cut for product in order["products"] for cut in product["cuts"]]
        assert [cut["id"] for cut in cuts] == [cut["id"] for cut in job["cutDetails"]]
        assert [cut["index"] for cut in cuts] == [0, 1]
        assert [cut["type"] for cut in cuts] == ["front", "detail"]
        assert [cut["processing"] for cut in cuts] == ["manual_review", "preserve"]
        assert all(cut["needsSubmission"] for cut in cuts)
        assert all("rejectionReason" not in cut for cut in cuts)
        assert all("reworkGuidance" not in cut for cut in cuts)
        prepared = {"revision": order["revision"], "cutIds": [cut["id"] for cut in cuts]}
        assert s.get(delivery_check, params=prepared).json() == {
            "revision": order["revision"],
            "missingCuts": [],
        }
        assert b.get(delivery_check, params=prepared).status_code == 403
        assert x.get(delivery_check, params=prepared).status_code == 404
        unknown = {**prepared, "cutIds": ["cut-from-another-order"]}
        assert s.get(delivery_check, params=unknown).status_code == 400
        empty = s.get(delivery_check, params={"revision": order["revision"]})
        assert [cut["cutId"] for cut in empty.json()["missingCuts"]] == prepared["cutIds"]
        assert s.get("/api/state").json()["jobs"][0] == job
        toggle(1, user_id=1)
        assert s.get(work_order).status_code == 403
        assert s.get(delivery_check, params=prepared).status_code == 403
        toggle(0, user_id=1)
        assert s.get(work_order).json() == order
    else:
        assert response.status_code == 409
        assert "컷 매핑" in response.json()["detail"]
        job = s.get("/api/state").json()["jobs"][0]
        assert s.get(delivery_check, params={"revision": len(job["events"])}).status_code == 409
    archive_url = "/api/jobs/1/approved-photos.zip"
    front, rejected_back = upload("blue"), upload("red")
    with closing(core.connect()) as db, db:
        db.execute(
            "UPDATE photos SET content_digest=NULL WHERE id=?", (front.rsplit("/", 1)[-1],)
        )
    same_front = upload("blue")
    post(s, "deliver", 400, photos={"0": front, "1": same_front})
    post(s, "deliver", photos={"0": front, "1": rejected_back})
    toggle(1)
    post(b, "pass", 403, index=0)
    toggle(0)
    post(b, "pass", index=0)
    reason_text = "배경이  남아 있습니다."
    post(b, "reject", 400, index=1, note=reason_text, point=[100, 101])
    post(b, "reject", index=1, note=reason_text, point=[0, 99])
    assert s.get("/api/state").json()["jobs"][0]["files"][1][-1]["point"] == [0, 99]
    if structured_cuts:
        revised_order = s.get(work_order).json()
        assert revised_order["stage"] == "revision"
        assert revised_order["revision"] > order["revision"]
        assert revised_order["approvedSample"] == order["approvedSample"]
        revised_cuts = [cut for product in revised_order["products"] for cut in product["cuts"]]
        assert [cut["id"] for cut in revised_cuts] == [cut["id"] for cut in cuts]
        assert [cut["needsSubmission"] for cut in revised_cuts] == [False, True]
        assert "rejectionReason" not in revised_cuts[0]
        assert "reworkGuidance" not in revised_cuts[0]
        assert revised_cuts[1]["rejectionReason"] == reason_text
        assert revised_cuts[1]["reworkGuidance"]["code"] == "background_residue"
        with closing(core.connect()) as db, db:
            original_doc = db.execute("SELECT doc FROM jobs WHERE id=1").fetchone()[0]
        doc = s.get("/api/state").json()["jobs"][0]
        doc.pop("id")
        assert doc["files"][1][-1]["note"] == reason_text
        legacy_rejection = doc["files"][1][-1]
        reason = legacy_rejection.pop("note")
        with closing(core.connect()) as db, db:
            db.execute("UPDATE jobs SET doc=? WHERE id=1", (core.encode(doc),))
        legacy_order = s.get(work_order)
        assert legacy_order.status_code == 200
        legacy_cut = legacy_order.json()["products"][1]["cuts"][0]
        assert legacy_cut["needsSubmission"] is True
        assert "rejectionReason" not in legacy_cut
        assert legacy_cut["reworkGuidance"]["code"] == "manual_review"
        legacy_rejection["note"] = reason
        first, second = doc["cutDetails"]
        second_id = second["id"]
        second["id"] = first["id"]
        with closing(core.connect()) as db, db:
            db.execute("UPDATE jobs SET doc=? WHERE id=1", (core.encode(doc),))
        conflict = s.get(work_order)
        assert conflict.status_code == 409 and "중복" in conflict.json()["detail"]
        second["id"] = second_id
        doc["cutDetails"].reverse()
        with closing(core.connect()) as db, db:
            db.execute("UPDATE jobs SET doc=? WHERE id=1", (core.encode(doc),))
        conflict = s.get(work_order)
        assert conflict.status_code == 409 and "순서" in conflict.json()["detail"]
        with closing(core.connect()) as db, db:
            db.execute("UPDATE jobs SET doc=? WHERE id=1", (original_doc,))
    assert b.get(archive_url).status_code == 409
    revised_back = upload("green")
    if structured_cuts:
        stale = s.post(
            "/api/job",
            json={
                "id": 1,
                "action": "deliver",
                "version": order["revision"],
                "photos": {"1": revised_back},
            },
        )
        assert stale.status_code == 400
        assert s.get(work_order).json() == revised_order
    post(s, "deliver", photos={"1": revised_back})
    assert b.get("/api/state").json()["jobs"][0]["revisionCount"] == 1
    if structured_cuts:
        post(b, "reject", index=1, note="추가 편집")
        post(s, "deliver", 403, photos={"1": revised_back})
        post(b, "proposeFee", 403, amount=1000, note="보정")
        post(s, "proposeFee", amount=10000, note="추가 보정")
        post(s, "approveFee", 403)
        post(b, "changeFee", note="비용 조정")
        post(s, "proposeFee", amount=5000, note="추가 보정")
        post(b, "approveFee", amount=1)
        revised_back = upload("purple")
        post(s, "deliver", photos={"1": revised_back})
    post(b, "pass", index=1)
    settlement = b.get("/api/state").json()["jobs"][0]["settlement"]
    assert settlement == {"amount": 5006 if structured_cuts else 6, "state": "정산 대기"}
    post(s, "confirmPaid", 400)
    post(s, "markPaid", 403)
    post(b, "markPaid")
    post(b, "markPaid", 400)
    post(s, "confirmPaid")
    rating = dict(stars=5, body="정확한 색감", publish=True)
    post(s, "rateStudio", 403, **rating)
    post(b, "rateStudio", 400, **dict(rating, publish=False))
    post(b, "rateStudio", **rating)
    post(b, "rateStudio", 400, **rating)
    reviews = client().get("/api/studios/1").json()["reviews"]
    assert len(reviews)==1 and set(reviews[0]) == {"stars", "date", "body"}
    post(b, "removeRating")
    assert client().get("/api/studios/1").json()["reviews"] == []
    assert b.get("/api/state").json()["jobs"][0]["settlement"]["state"] == "정산 완료"
    assert s.get(work_order).status_code == 409
    for account in (s, a, x, client()):
        assert account.get(archive_url).status_code == 403
    archive = b.get(archive_url)
    assert archive.status_code == 200
    assert archive.headers["content-type"] == "application/zip"
    assert (
        archive.headers["content-disposition"] == 'attachment; filename="project-1.zip"'
    )
    with ZipFile(BytesIO(archive.content)) as bundle:
        back_name = "cut-02-v3.png" if structured_cuts else "cut-02-v2.png"
        assert bundle.namelist() == ["cut-01-v1.png", back_name]
        assert bundle.read("cut-01-v1.png") == b.get(front).content
        assert bundle.read(back_name) == b.get(revised_back).content
    toggle(1)
    assert b.get(archive_url).status_code == 200
    toggle(0)
    post(s, "return")
    post(b, "confirmReturn")
    j = b.get("/api/state").json()["jobs"][0]
    assert j["status"] == "완료" and j["returnState"] == "반환 완료"
    assert [len(f) for f in j["files"]] == [1, 3 if structured_cuts else 2]
    c = client()
    info = dict(
        mode="join",
        role="admin",
        email="example@localhost.test",
        password="local-testing",
        agree=True,
        name="example",
    )
    assert c.post("/api/auth", json=info).status_code == 422
    info["role"] = "studio"
    assert c.post("/api/auth", json=info).status_code == 200
    assert c.post("/api/auth", json={"mode": "out"}).status_code == 200
    info = {"mode": "login", "email": info["email"], "password": info["password"]}
    assert c.post("/api/auth", json=info).status_code == 200
    assert c.get("/api/state").json()["jobs"] == []
    info = {
        "mode": "join",
        "role": "brand",
        "email": "other@localhost.test",
        "password": "local-testing",
        "name": "다른 브랜드",
        "agree": True,
    }
    assert c.post("/api/auth", json=info).status_code == 200
    assert c.get(archive_url).status_code == 404


@pytest.mark.parametrize(
    "reason",
    ["배경 잔여 없음", "구도 불일치?", "배경 잔여와 구도 불일치", "전체적으로 수정 필요"],
)
def test_unclear_rework_reason_requires_manual_review(reason):
    from backend.projects import rework_guidance

    assert rework_guidance(reason)["code"] == "manual_review"
