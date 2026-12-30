"""Run separately against a disposable local database with the migration applied."""

import os
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from io import BytesIO
from urllib.parse import parse_qs, urlsplit
from zipfile import ZipFile

import httpx
import psycopg
from fastapi.testclient import TestClient
from PIL import Image


def test_cloud(monkeypatch):
    # The test never connects to a remote database or Supabase account.
    assert (
        os.environ["PGHOST"] == "127.0.0.1"
        and os.environ["PGDATABASE"] == "ppadeon_test"
    )
    admin_password = "postgres-test-only-56782"
    origin = "https://demo.web.app"
    fake_url = "postgresql://ppadeon_api.example:fake@demo.example:6543/postgres"
    for k, v in {
        "PPA_CLOUD": "1",
        "PPA_PUBLIC_URL": origin,
        "PPA_DATABASE_URL": fake_url,
        "PPA_DEMO": "0",
        "SUPABASE_URL": "https://demo.supabase.co",
        "SUPABASE_SECRET_KEY": "sb_secret_test",
        "PPA_ADMIN_PASSWORD": admin_password,
        "PPA_KAKAO_CLIENT_ID": "test",
    }.items():
        monkeypatch.setenv(k, v)
    original = psycopg.connect

    def connect(url, **kw):
        assert url == fake_url and kw.pop("sslmode") == "verify-full"
        assert kw.pop("sslrootcert").endswith("prod-ca-2021.crt") and kw["prepare_threshold"] is None
        return original(
            user="ppadeon_api",
            host="127.0.0.1",
            dbname="ppadeon_test",
            sslmode="disable",
            **kw,
        )

    monkeypatch.setattr(psycopg, "connect", connect)
    files = {}

    def request(method, url, headers, **kw):
        assert headers["apikey"] == "sb_secret_test" and "Authorization" not in headers
        assert url.startswith("https://demo.supabase.co/storage/v1/")
        if url.endswith("/bucket/ppadeon-photos"):
            return httpx.Response(200, json={"id": "ppadeon-photos", "public": False})
        key = url.rsplit("/", 1)[1]
        if method == "POST":
            assert key not in files and "/object/ppadeon-photos/" in url
            files[key] = (kw["content"], headers["Content-Type"])
            return httpx.Response(200)
        assert method == "GET" and "/object/authenticated/ppadeon-photos/" in url
        body, mime = files[key]
        return httpx.Response(200, content=body, headers={"content-type": mime})

    monkeypatch.setattr(httpx, "request", request)
    import pytest
    from fastapi import HTTPException

    from backend import social, storage
    from server import app

    def client():
        return TestClient(
            app, base_url=origin, headers={"x-ppadeon": "web", "origin": origin}
        )

    def post(c, path, **kw):
        r = c.post("/api/" + path, json=kw)
        assert r.status_code == 200, r.text
        return r.json()

    b, s, g = client(), client(), client()
    assert g.get("/api/health").json()["cloud"]
    assert g.get("/downloads/ppadeon-v2.4.html").status_code == 404
    assert g.post("/api/auth", json={"mode": "demo", "id": 1}).status_code == 403
    assert (
        g.post(
            "/api/auth", json={"mode": "out"}, headers={"origin": "https://other.test"}
        ).status_code
        == 403
    )

    def join(c, role, **extra):
        data = dict(
            mode="join",
            email=secrets.token_hex(6) + "@example.test",
            name="기업",
            role=role,
            password=secrets.token_hex(12),
            agree=True,
            **extra,
        )
        r = c.post("/api/auth", json=data)
        assert r.status_code == 200, r.text
        assert "Secure" in r.headers["set-cookie"] and list(c.cookies.keys()) == [
            "__session"
        ]
        assert c.post("/api/auth", json=data).status_code == 400
        return r.json()["id"]

    def chunks():
        yield b'{"mode":'
        yield b'"out"}'

    assert (
        g.post(
            "/api/auth", content=chunks(), headers={"Content-Type": "application/json"}
        ).status_code
        == 200
    )
    assert g.post("/api/auth", content=iter([b"x" * 64001])).status_code == 413
    sid = join(
        s,
        "studio",
        company=dict(
            name="기업",
            industry="기타",
            size="1인",
            overseas=False,
            registration="1234567890",
        ),
    )
    join(b, "brand")
    admin = client()
    post(
        admin,
        "auth",
        mode="admin",
        email="admin@ppadeon.local",
        password=admin_password,
    )
    post(admin, "toggle", id=sid, active=1, reason="test")
    post(admin, "toggle", id=sid, active=0, reason="test")
    post(
        g,
        "inquiries",
        company="테스트",
        email="demo@example.test",
        message="가입",
        agree=True,
    )
    dashboard = admin.get("/api/state").json()
    assert (
        dashboard["logs"]
        and dashboard["inquiries"]
        and dashboard["companies"][str(sid)]["industry"] == "기타"
    )

    def picture(job=0):
        buf = BytesIO()
        Image.new("RGB", (10, 10), "blue").save(buf, format="PNG")
        r = s.post(f"/api/upload?job={job}", files={"file": ("x.png", buf.getvalue())})
        assert r.status_code == 200, r.text
        return r.json()

    pic = picture()
    assert g.get(pic).status_code == 403
    post(
        s,
        "profile",
        activityName="촬영실",
        category="패션",
        bio="소개",
        photo=pic,
        gallery=[picture()],
        services=[dict(specialty="의류 누끼컷", unit="컷", price=5000)],
    )
    assert g.get(pic).status_code == 403
    post(admin, "admin/review", id=sid, version=1, decision="approved")
    assert g.get(pic).headers["content-type"] == "image/jpeg"
    for _ in range(2):
        post(b, "bookmark", id=sid, saved=True)
    assert b.get("/api/state").json()["saved"] == [sid]
    today = str(date.today())
    dates = dict(sample=today, shoot=today, due=today)
    post(
        b,
        "job",
        action="new",
        title="촬영",
        studio=sid,
        budget="협의",
        criteria="흰 배경",
        products=[{"name": "상의", "views": [{"label": "정면", "count": 1}]}],
        **dates,
    )

    def job():
        return b.get("/api/state").json()["jobs"][0]

    jid = job()["id"]
    quote = dict(
        id=jid,
        version=1,
        action="quote",
        arrival=today,
        valid=today,
        reply=today,
        **dates,
        testCost=0,
        mainCost=1,
        editCost=0,
        otherCost=0,
        terms="포함",
    )

    def send(_):
        actor = client()
        actor.cookies.update(s.cookies)
        return actor.post("/api/job", json=quote).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(send, range(2))) == [200, 400]
    assert len(job()["quotes"]) == 1

    def step(c, action, **kw):
        post(c, "job", id=jid, action=action, version=len(job()["events"]), **kw)

    step(b, "approve")
    step(b, "send")
    step(s, "receive")
    sample = picture(jid)
    assert b.get(sample).status_code == 403
    step(s, "sample", photo=sample)
    assert b.get(sample).status_code == 200 and g.get(sample).status_code == 403
    step(b, "accept")
    work_order = f"/api/jobs/{jid}/work-order"
    assert s.get(work_order).status_code == 409
    step(s, "proposeSchedule", shoot=today, due=today)
    step(b, "confirmSchedule")
    step(s, "start")
    assert b.get(work_order).status_code == 403
    order = s.get(work_order).json()
    assert order["stage"] == "main" and order["projectId"] == jid
    assert order["products"][0]["cuts"][0]["type"] == "front"
    step(s, "deliver", photos={"0": picture(jid)})
    path = f"/api/jobs/{jid}/approved-photos.zip"
    assert b.get(path).status_code == 409
    step(b, "pass", index=0)
    assert g.get(path).status_code == 403
    with ZipFile(BytesIO(b.get(path).content)) as z:
        assert z.namelist() == ["cut-01-v1.png"]
    post(b, "auth", mode="out")
    assert b.get("/api/state").json()["user"] is None
    sub = secrets.token_hex(8)
    monkeypatch.setattr(social, "identity", lambda *args: sub)

    def oauth():
        start = g.get("/api/social/kakao/start", follow_redirects=False)
        state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
        assert list(g.cookies.keys()) == ["__session"]
        return g.get(
            "/api/social/kakao/callback?code=fake&state=" + state,
            follow_redirects=False,
        ).headers["location"]

    assert oauth().startswith("/signup")
    post(g, "social/complete", role="brand", name="브랜드", agree=True)
    assert g.get("/api/state").json()["user"]["role"] == "brand"
    post(g, "auth", mode="out")
    assert oauth() == "/brand"
    assert g.get("/api/state").json()["user"]["role"] == "brand"
    monkeypatch.setattr(
        httpx,
        "request",
        lambda *a, **kw: httpx.Response(
            200, json={"public": True, "id": "ppadeon-photos"}
        ),
    )
    with pytest.raises(RuntimeError):
        storage.check_bucket()
    with pytest.raises(HTTPException):
        storage.get("../bad")
