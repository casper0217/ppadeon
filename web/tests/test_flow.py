from datetime import date
from io import BytesIO
from zipfile import ZipFile

from fastapi.testclient import TestClient
from PIL import Image


def test_workflow(tmp_path, monkeypatch):
    monkeypatch.setenv("PPA_DATA", str(tmp_path))
    monkeypatch.setenv("PPA_DEMO", "1")
    import server
    from backend import core

    monkeypatch.setattr(core, "DATA", tmp_path)
    server.init()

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

    def toggle(state):
        assert (
            a.post(
                "/api/toggle", json=dict(id=9, active=state, reason="test")
            ).status_code
            == 200
        )

    post(
        b,
        "new",
        title="캠페인",
        studio=1,
        budget="협의",
        cuts="A,B",
        criteria="white",
        returnItem=True,
        **dates,
    )
    post(x, "quote", 403)
    q = dict(
        **dates,
        arrival=today,
        valid=today,
        reply=today,
        testCost=1,
        mainCost=2,
        editCost=3,
        otherCost=0,
        terms="terms",
    )
    post(s, "quote", **q)
    post(b, "change", note="변경")
    post(s, "quote", **q)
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
    post(s, "sample", photo=upload())
    toggle(1)
    post(b, "accept", 403)
    toggle(0)
    post(b, "accept")
    post(s, "start")
    archive_url = "/api/jobs/1/approved-photos.zip"
    front, rejected_back = upload("blue"), upload("red")
    post(s, "deliver", photos={"0": front, "1": rejected_back})
    post(b, "pass", index=0)
    post(b, "reject", index=1, note="잘림")
    assert b.get(archive_url).status_code == 409
    revised_back = upload("green")
    post(s, "deliver", photos={"1": revised_back})
    post(b, "pass", index=1)
    for account in (s, a, x, client()):
        assert account.get(archive_url).status_code == 403
    archive = b.get(archive_url)
    assert archive.status_code == 200
    assert archive.headers["content-type"] == "application/zip"
    assert (
        archive.headers["content-disposition"] == 'attachment; filename="project-1.zip"'
    )
    with ZipFile(BytesIO(archive.content)) as bundle:
        assert bundle.namelist() == ["cut-01-v1.png", "cut-02-v2.png"]
        assert bundle.read("cut-01-v1.png") == b.get(front).content
        assert bundle.read("cut-02-v2.png") == b.get(revised_back).content
    post(s, "return")
    post(b, "confirmReturn")
    j = b.get("/api/state").json()["jobs"][0]
    assert j["status"] == "완료" and j["returnState"] == "반환 완료"
    assert [len(f) for f in j["files"]] == [1, 2]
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
