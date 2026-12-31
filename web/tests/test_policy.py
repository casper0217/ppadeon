import hashlib
import sqlite3
import time
from contextlib import closing, contextmanager
from datetime import date, datetime, timezone
from io import BytesIO
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from PIL import Image


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("PPA_DEMO", "1")
    monkeypatch.setenv("PPA_DATA", str(tmp_path))
    import server
    from backend import core

    monkeypatch.setattr(core, "DATA", tmp_path)
    core.init()

    def client(uid=None):
        c = TestClient(server.app, headers={"x-ppadeon": "web"})
        if uid:
            assert (
                c.post("/api/auth", json={"mode": "demo", "id": uid}).status_code == 200
            )
        return c

    return core, client


def test_project_photo_and_chat_access_by_account(env, monkeypatch, tmp_path):
    core, client = env
    from backend import chatbot

    brand_a, brand_b, guest = client(), client(), client()
    studio, other_studio, admin = client(1), client(2), client(10)
    company = {
        "name": "공동 브랜드",
        "registration": "1234567890",
        "overseas": False,
        "industry": "패션·의류",
        "size": "2~9명",
    }
    brand_ids = []
    for number, brand in enumerate((brand_a, brand_b), 1):
        joined = brand.post(
            "/api/auth",
            json={
                "mode": "join",
                "role": "brand",
                "agree": True,
                "name": company["name"],
                "email": f"contact-{number}@example.test",
                "password": "test-only-passphrase",
                "company": company,
            },
        )
        assert joined.status_code == 200, joined.text
        brand_ids.append(joined.json()["id"])
    assert brand_ids[0] != brand_ids[1]

    today = date.today().isoformat()
    dates = dict(sample=today, shoot=today, due=today)
    titles = ["A 담당 비공개 촬영", "B 담당 비공개 촬영"]
    jobs = []
    for brand, title in zip((brand_a, brand_b), titles, strict=True):
        created = brand.post(
            "/api/job",
            json={
                "action": "new",
                "studio": 1,
                "title": title,
                "budget": "500000",
                "criteria": "흰 배경",
                **dates,
                "products": [
                    {"name": "코트", "views": [{"label": "정면", "count": 1}]}
                ],
            },
        )
        assert created.status_code == 200, created.text
        jobs.append(created.json())

    def state(account):
        return account.get("/api/state").json()

    for brand, job in zip((brand_a, brand_b), jobs, strict=True):
        assert [item["id"] for item in state(brand)["jobs"]] == [job]
    for account in (other_studio, admin, guest):
        assert not state(account)["jobs"]
    assert {item["id"] for item in state(studio)["jobs"]} == set(jobs)

    job_id = jobs[0]

    def act(account, action, expected=200, **extra):
        version = next(
            len(item["events"])
            for item in state(studio)["jobs"]
            if item["id"] == job_id
        )
        result = account.post(
            "/api/job",
            json={
                "id": job_id,
                "version": version,
                "action": action,
                **extra,
            },
        )
        assert result.status_code == expected, result.text

    def upload(color):
        buffer = BytesIO()
        Image.new("RGB", (32, 32), color).save(buffer, "PNG")
        result = studio.post(
            f"/api/upload?job={job_id}",
            files={
                "file": ("cut.png", buffer.getvalue(), "image/png"),
            },
        )
        assert result.status_code == 200, result.text
        return result.json()

    act(
        studio,
        "quote",
        **dates,
        arrival=today,
        reply=today,
        testCost=0,
        mainCost=50000,
        editCost=0,
        otherCost=0,
        terms="테스트",
    )
    act(brand_b, "approve", 403)
    act(brand_a, "approve")
    act(brand_a, "send")
    act(studio, "receive")
    sample = upload("white")
    assert brand_a.get(sample).status_code == 403
    act(studio, "sample", photo=sample)
    act(brand_a, "accept")
    act(studio, "proposeSchedule", shoot=today, due=today)
    act(brand_a, "confirmSchedule")
    act(studio, "start")
    delivery = upload("blue")
    assert brand_a.get(delivery).status_code == 403
    act(studio, "deliver", photos={"0": delivery})
    act(brand_b, "pass", 403, index=0)
    act(brand_a, "pass", index=0)

    for path in (sample, delivery):
        for account in (brand_a, studio):
            response = account.get(path)
            assert response.status_code == 200
            assert response.headers["cache-control"] == "no-store"
        for account in (brand_b, other_studio, admin, guest):
            assert account.get(path).status_code == 403
    archive = f"/api/jobs/{job_id}/approved-photos.zip"
    assert brand_a.get(archive).status_code == 200
    assert brand_b.get(archive).status_code == 404
    for account in (studio, other_studio, admin, guest):
        assert account.get(archive).status_code == 403

    monkeypatch.setattr(chatbot, "_ask_llm", lambda instructions, *_: instructions)
    answer_b = brand_b.post(
        "/api/chatbot", json={"message": "진행 상태 알려줘"}
    ).json()["answer"]
    assert titles[1] in answer_b and titles[0] not in answer_b

    inquiry = brand_a.post(
        "/api/chatbot/support", json={"message": "제품 반환 문의입니다."}
    )
    assert inquiry.status_code == 200
    admin_state = state(admin)
    assert {"users", "companies", "logs", "inquiries", "summary"} <= admin_state.keys()
    assert all(
        set(item) == {"id", "status", "brand", "studio", "due"}
        and (item["due"] is None or date.fromisoformat(item["due"]))
        for item in admin_state["summary"]
    )
    assert all(title not in str(admin_state["summary"]) for title in titles)
    assert any("제품 반환 문의" in item["message"] for item in admin_state["inquiries"])
    for account in (brand_b, other_studio, guest):
        assert {"inquiries", "summary", "logs"}.isdisjoint(state(account))

    # Run the real authorization and history queries against isolated fixtures.
    @contextmanager
    def history_db():
        with closing(sqlite3.connect(tmp_path / "chat-fixtures.sqlite")) as db, db:
            db.row_factory = sqlite3.Row
            db.create_function("now", 0, lambda: today)
            yield db

    with history_db() as db:
        db.execute("""CREATE TABLE chat_turns (
            id INTEGER PRIMARY KEY, brand_id INTEGER, question TEXT,
            response TEXT, created TEXT, deleted_at TEXT, request_id TEXT)""")
        db.executemany(
            "INSERT INTO chat_turns VALUES(?,?,?,?,?,?,?)",
            [
                (1, brand_ids[0], "담당자 A의 대화", "답변 A", today, None, "req-a"),
                (2, brand_ids[1], "담당자 B의 대화", "답변 B", today, None, "req-b"),
                (3, brand_ids[0], "삭제된 대화", None, today, today, "deleted"),
            ],
        )
    monkeypatch.setattr(chatbot, "_history_enabled", lambda: True)
    monkeypatch.setattr(chatbot, "_history_transaction", history_db)
    cutoff = datetime(2027, 1, 11, 15, tzinfo=timezone.utc).timestamp()
    clock = SimpleNamespace(time=lambda: cutoff - 1)
    monkeypatch.setattr(chatbot, "time", clock)
    own_history = "/api/chatbot/history"
    admin_history = f"/api/admin/chatbot/history?account_id={brand_ids[0]}"
    assert [(t["id"], t["requestId"]) for t in brand_a.get(own_history).json()["turns"]] == [(1, "req-a")]
    assert [
        t["id"]
        for t in brand_b.get(f"{own_history}?account_id={brand_ids[0]}").json()["turns"]
    ] == [2]
    assert brand_b.post(f"{own_history}/delete", json={"id": 1}).status_code == 404
    for account in (studio, other_studio, admin, guest):
        assert account.get(own_history).status_code == 403
    for account in (brand_a, brand_b, studio, other_studio, admin, guest):
        assert account.get(admin_history).status_code == 403

    # A public demo switch must never create a session for a privileged viewer.
    viewer = client()
    login = viewer.post("/api/auth", json={"mode": "demo", "id": 101})
    assert login.status_code == 403
    assert viewer.get(admin_history).status_code == 403
    with core.transaction() as db:
        db.execute("DELETE FROM demo_chat_setup WHERE name='viewer-passwords-v1'")
        db.execute(
            "INSERT INTO sessions VALUES(?,?,?)",
            (
                hashlib.sha256(b"old-viewer-session").hexdigest(),
                101,
                time.time() + 3600,
            ),
        )
    core.init()
    with core.transaction() as db:
        assert not db.execute("SELECT 1 FROM sessions WHERE uid=101").fetchone()
    assert state(admin)["user"]["role"] == "admin"

    for uid in range(101, 107):
        password = f"fixture-password-{uid}"
        monkeypatch.setenv(f"PPA_DEMO_CHAT_VIEWER_PASSWORD_{uid}", password)
        if uid == 101:
            wrong = viewer.post(
                "/api/auth",
                json={
                    "mode": "demo_viewer",
                    "id": uid,
                    "password": "wrong-password",
                },
            )
            assert wrong.status_code == 403
        login = viewer.post(
            "/api/auth",
            json={
                "mode": "demo_viewer",
                "id": uid,
                "password": password,
            },
        )
        assert login.status_code == 200, login.text
        assert login.json()["role"] == "chat_viewer"
        assert not state(viewer)["jobs"]
        assert {"inquiries", "summary", "logs"}.isdisjoint(state(viewer))
        assert viewer.get(sample).status_code == viewer.get(delivery).status_code == 403
        assert viewer.get("/api/admin/chatbot/accounts").status_code == 200
        assert [t["id"] for t in viewer.get(admin_history).json()["turns"]] == [1]
        assert viewer.post(f"{own_history}/delete", json={"id": 1}).status_code == 403
    assert any("열람자 #106" in item for item in state(admin)["logs"])
    assert (
        admin.post(
            "/api/toggle", json={"id": 106, "active": 1, "reason": "권한 테스트"}
        ).status_code
        == 200
    )
    assert viewer.get(admin_history).status_code == 403
    assert (
        admin.post(
            "/api/toggle", json={"id": 106, "active": 0, "reason": "테스트 복구"}
        ).status_code
        == 200
    )
    assert viewer.get(admin_history).status_code == 200
    clock.time = lambda: cutoff
    assert viewer.get(admin_history).status_code == 403


def test_browser_policy(env):
    _, client = env
    c = client()
    resp = c.get("/api/state")
    assert "frame-ancestors 'none'" in resp.headers["content-security-policy"]
    assert resp.headers["cache-control"] == "no-store"
    assert (
        c.post(
            "/api/auth",
            json={"mode": "out"},
            headers={"origin": "https://other.example"},
        ).status_code
        == 403
    )
    assert (
        c.post("/api/auth", json={"mode": "out"}, headers={"x-ppadeon": ""}).status_code
        == 403
    )
    assert c.post("/api/job", json={"note": "x" * 65000}).status_code == 413
    assert (
        c.post("/api/auth", json={"mode": "other", "password": "hidden"}).status_code
        == 422
    )
    assert (
        "hidden"
        not in c.post("/api/auth", json={"mode": "other", "password": "hidden"}).text
    )


def test_password_upgrade_and_logout(env):
    core, client = env
    email = "user@example.test"
    old = "old-password"
    pw = hashlib.scrypt(old.encode(), salt=b"123", n=2**14, r=8, p=1).hex()
    with closing(core.connect()) as db, db:
        db.execute(
            "INSERT INTO users(email,name,role,salt,pw) VALUES(?,'legacy','brand','123',?)",
            (email, pw),
        )
    a, b = client(), client()
    for c in (a, b):
        r = c.post("/api/auth", json=dict(mode="login", email=email, password=old))
        assert r.status_code == 200 and "HttpOnly" in r.headers["set-cookie"]
    with closing(core.connect()) as db:
        assert (
            db.execute("SELECT pw FROM users WHERE email=?", (email,))
            .fetchone()[0]
            .startswith("$argon2id$")
        )
        assert not db.execute(
            "SELECT 1 FROM sessions WHERE token=?", (a.cookies.get(core.COOKIE),)
        ).fetchone()
    assert (
        a.post(
            "/api/password", json=dict(current=old, new="new-password-123")
        ).status_code
        == 200
    )
    assert b.get("/api/state").json()["user"] is None
    assert a.get("/api/state").json()["user"]["role"] == "brand"
    assert (
        b.post(
            "/api/auth", json=dict(mode="login", email=email, password=old)
        ).status_code
        == 403
    )


def test_login_limit(env):
    core, client = env
    with closing(core.connect()) as db, db:
        db.executemany(
            "INSERT INTO auth_attempts VALUES('testclient',?)",
            [(core.time.time(),)] * 15,
        )
    assert (
        client()
        .post(
            "/api/auth",
            json=dict(mode="login", email="a@example.test", password="test-login-123"),
        )
        .status_code
        == 429
    )


def test_studio_bookmarks_and_views(env):
    _, client = env
    b, s = client(9), client(1)
    assert s.post("/api/bookmark", json=dict(id=1, saved=True)).status_code == 403
    for saved in (True, True, False):
        assert b.post("/api/bookmark", json=dict(id=1, saved=saved)).status_code == 200
        assert b.get("/api/state").json()["saved"] == ([1] if saved else [])
    today = str(date.today())
    products = [
        dict(
            name=name, views=[dict(label="정면", count=1), dict(label="상세", count=2)]
        )
        for name in ["A", "B"]
    ]
    job = dict(
        action="new",
        studio=1,
        title="제품",
        budget="500000",
        sample=today,
        shoot=today,
        due=today,
        criteria="흰색",
        products=products,
    )
    assert b.post("/api/job", json=job).status_code == 200
    cuts = s.get("/api/state").json()["jobs"][0]["cutDetails"]
    assert len(cuts) == 6 and len({c["id"] for c in cuts}) == 6
    assert len({c["productId"] for c in cuts}) == 2
    products[0]["views"][0]["count"] = 30
    assert b.post("/api/job", json=job).status_code == 400
    assert len(s.get("/api/state").json()["jobs"]) == 1


def test_public_image_derivative(env):
    _, client = env
    s = client(1)
    for fmt in ["TIFF", "JPEG"]:
        buf = BytesIO()
        exif = Image.Exif()
        exif[315] = "PRIVATE"
        Image.new("RGB", (2000, 40)).save(buf, fmt, exif=exif)
        result = s.post("/api/upload", files={"file": ("sample.jpg", buf.getvalue())})
        if fmt == "TIFF":
            assert result.status_code == 400
            continue
        key = result.json()
        assert client().get(key).status_code == 403
        assert (
            s.post(
                "/api/profile",
                json={
                    "photo": key,
                    "category": "리빙",
                    "activityName": "사진실",
                    "services": [
                        {"specialty": "고스트컷", "price": "10000", "unit": "컷"}
                    ],
                    "city": "서울",
                    "bio": "작업실",
                },
            ).status_code
            == 200
        )
        with Image.open(BytesIO(client().get(key).content)) as im:
            assert im.width == 1920 and not im.getexif()


def test_private_mode(tmp_path):
    # A separate process reads deployment settings just as a new uvicorn worker would.
    import os
    import secrets
    import subprocess
    import sys
    from pathlib import Path

    script = """
import os
from server import app
from fastapi.testclient import TestClient
c=TestClient(app, headers={"x-ppadeon":"web"})
state=c.get("/api/state").json()
assert not state["demo"] and state["studios"]==[]
assert c.post("/api/auth",json=dict(mode="demo",id=10)).status_code==403
login=dict(email="admin@ppadeon.local",password=os.environ["PPA_ADMIN_PASSWORD"])
assert c.post("/api/auth",json={**login,"mode":"login"}).status_code==403
assert c.post("/api/auth",json={**login,"mode":"admin"}).status_code==200
assert c.get("/api/state").json()["user"]["role"]=="admin"
"""
    subprocess.run(
        [sys.executable, "-c", script],
        check=True,
        cwd=Path(__file__).resolve().parents[1],
        env=dict(
            os.environ,
            PPA_DATA=str(tmp_path),
            PPA_DEMO="0",
            PPA_ADMIN_PASSWORD=secrets.token_urlsafe(16),
        ),
    )


def test_gallery_ownership_and_removal(env):
    _, client = env
    s = client(1)
    other = client(2)
    buf = BytesIO()
    Image.new("RGB", (40, 50)).save(buf, "PNG")

    def send(c):
        return c.post(
            "/api/upload", files={"file": ("item.png", buf.getvalue())}
        ).json()

    a, b = send(s), send(s)
    profile = {
        "city": "city",
        "activityName": "사진실",
        "services": [{"specialty": "바닥컷", "price": 123, "unit": "컷"}],
        "bio": "intro",
        "category": "product",
        "photo": a,
    }
    assert (
        s.post("/api/profile", json={**profile, "gallery": [send(other)]}).status_code
        == 403
    )
    assert s.post("/api/profile", json={**profile, "gallery": [b]}).status_code == 200
    guest = client()
    assert guest.get(b).status_code == 200
    assert s.post("/api/profile", json={**profile, "gallery": []}).status_code == 200
    assert guest.get(b).status_code == 403
    assert guest.get(a).status_code == 200


def test_portfolio_upload_and_count_limits(env):
    _, client = env
    studio = client(1)
    buf = BytesIO()
    Image.new("RGB", (12, 12)).save(buf, "PNG")
    small = buf.getvalue()
    limit = small.ljust(20_000_000, b"\0")

    def upload(data, query=""):
        return studio.post("/api/upload" + query, files={"file": ("work.png", data)})

    first = upload(limit, "?job=0")
    assert first.status_code == 200
    assert upload(limit + b"x").status_code == 400
    assert upload(limit, "?job=1").status_code == 413
    profile = dict(
        activityName="포트폴리오 테스트", bio="촬영", category="의류 WOMEN",
        photo=first.json(), gallery=[upload(small).json() for _ in range(99)],
        services=[dict(specialty="바닥컷", price=8000, unit="컷")],
        workFiles=["가" * 210 + ".png"] * 100,
    )
    assert studio.post("/api/profile", json=profile).status_code == 200
    assert len(studio.get("/api/state").json()["user"]["gallery"]) == 99
    profile["gallery"].append(upload(small).json())
    profile["workFiles"].append("extra.png")
    rejected = studio.post("/api/profile", json=profile)
    assert rejected.status_code == 400 and "100장" in rejected.json()["detail"]


def test_studio_onboarding_and_public_prices(env):
    core, client = env
    s, guest = client(), client()
    company = {
        "name": "법인 비공개",
        "industry": "기타",
        "registration": "1234567890",
        "size": "1인",
        "overseas": False,
        "referrer": "",
    }
    data = {
        "mode": "join",
        "role": "studio",
        "name": company["name"],
        "email": "photo@example.test",
        "password": "test-account-123",
        "agree": True,
        "company": company,
    }
    uid = s.post("/api/auth", json=data).json()["id"]
    assert len(s.get("/api/state").json()["profileOptions"]["specialties"]) == 9
    buf = BytesIO()
    Image.new("RGB", (24, 24)).save(buf, format="PNG")
    photo = s.post("/api/upload", files={"file": ("work.png", buf.getvalue())}).json()
    cut = {"specialty": "바닥컷", "price": "15000", "unit": "컷"}
    video = {"specialty": "고스트컷", "price": 150000, "unit": "컷"}
    options = {"maxCuts": 5, "tags": []}
    profile = {
        "activityName": "  여름 사진관  ",
        "bio": "가" * 300,
        "category": "패션",
        "photo": photo,
        "services": [video, cut],
        "workShots": ["고스트컷"],
        "price": 1,
    }
    for invalid in [
        {"activityName": " "},
        {"activityName": "법인비공개"},
        {"activityName": "x" * 41},
        {"bio": "가" * 301},
        {"workShots": [""]},
        {"workShots": ["의류 누끼컷"]},
        {"workFiles": ["W01_팬츠_마네킹컷_정면_001.png"]},  # 파일 이름과 다른 컷 종류
        {"services": []},
        {"services": [cut, cut]},
        {"services": [None]},
        {"services": [{**cut, "specialty": "미등록"}]},
        {"services": [{**cut, "unit": "기타"}]},
        *({"services": [{**cut, "price": v}]} for v in (0, -1, 0.3, "abc", 1000000000)),
    ]:
        assert s.post("/api/profile", json={**profile, **invalid}).status_code == 400
    assert all(row["id"] != uid for row in guest.get("/api/state").json()["studios"])
    assert guest.get(photo).status_code == 403
    assert s.post("/api/profile", json=profile).status_code == 200
    public = guest.get("/api/state")
    assert company["name"] not in public.text
    row = next(r for r in public.json()["studios"] if r["id"] == uid)
    # 바닥컷 사진은 없으므로 고스트컷 상품만 공개된다. 스튜디오에게는 이유가 보인다.
    assert row["name"] == "여름 사진관" and row["price"] == 150000
    assert row["services"] == [{**video, **options}] and row["bio"] == profile["bio"]
    assert row["cover"] == photo and row["workShots"] == ["고스트컷"]
    assert s.get("/api/state").json()["user"]["services"] == [
        {**video, **options, "status": "공개"},
        {**cut, "price": 15000, **options, "status": "이미지 등록 필요"},
    ]
    assert (
        s.post(
            "/api/profile",
            json={**profile, "activityName": "여름 영상", "services": [video]},
        ).status_code
        == 200
    )
    user = s.get("/api/state").json()["user"]
    assert (
        user["name"] == "여름 영상"
        and user["price"] == 150000
        and user["services"] == [{**video, **options, "status": "공개"}]
    )
    with closing(core.connect()) as db:
        assert (
            db.execute("SELECT name FROM companies WHERE uid=?", (uid,)).fetchone()[0]
            == company["name"]
        )


def test_company_registration_private(env):
    core, client = env
    c = client()
    company = dict(
        name="사내 테스트",
        industry="기타",
        registration="1234567890",
        size="1인",
        overseas=False,
        referrer="테스트 추천인",
    )
    data = dict(
        mode="join",
        role="brand",
        name=company["name"],
        email="new-corp@example.test",
        password="test-account-123",
        agree=True,
        company=company,
    )
    assert (
        c.post(
            "/api/auth", json={**data, "company": {**company, "registration": ""}}
        ).status_code
        >= 400
    )
    assert (
        c.post(
            "/api/auth", json={**data, "company": {**company, "registration": "123"}}
        ).status_code
        >= 400
    )
    user = c.post("/api/auth", json=data).json()
    assert user["role"] == "brand"
    assert "registration" not in c.get("/api/state").text
    with closing(core.connect()) as db:
        assert (
            db.execute(
                "SELECT registration FROM companies WHERE uid=?", (user["id"],)
            ).fetchone()[0]
            == company["registration"]
        )
    data.update(
        email="global@example.test",
        company={**company, "registration": "", "overseas": True},
    )
    assert client().post("/api/auth", json=data).status_code == 200


def test_inquiries_private(env):
    _, client = env
    c = client()
    data = dict(
        company="테스트",
        email="business@example.test",
        message="스튜디오 입점 문의",
        agree=True,
    )
    assert c.post("/api/inquiries", json={**data, "agree": False}).status_code >= 400
    assert c.post("/api/inquiries", json=data).status_code == 200
    for uid in (None, 1, 9):
        assert data["email"] not in client(uid).get("/api/state").text
    assert client(10).get("/api/state").json()["inquiries"][0]["email"] == data["email"]


def test_lan_origin(env, monkeypatch):
    _, client = env
    monkeypatch.setenv("PPA_LAN_HOSTS", "127.0.0.1,192.168.0.10")
    assert (
        client().get("/api/state", headers={"host": "127.0.0.1:8715"}).status_code
        == 403
    )


def test_report_metadata_only(env):
    from starlette.requests import Request

    from backend.report import download, tables

    core, _ = env
    with closing(core.connect()) as db, db:
        db.execute("INSERT INTO logs(msg) VALUES('private-test-record')")
    req = Request(
        dict(
            type="http",
            scheme="http",
            path="/downloads/ppadeon-v2.4.html",
            client=("127.0.0.1", 30100),
            headers=[(b"host", b"127.0.0.1:8715")],
        )
    )
    response = download(req)
    content = response.body.decode()
    assert "attachment" in response.headers["content-disposition"]
    assert "private-test-record" not in content
    assert all("<td>" + name + "</td>" in content for name in tables)
    for text in (
        "시스템 아키텍처",
        "기술 스택",
        "react ",
        "fastapi ",
        "/api/job",
        "serve.py",
    ):
        assert text in content
    assert "버전 확인 필요" not in content


def test_demo_catalog_and_multiple_categories(env):
    from collections import Counter

    from backend.demo_catalog import CATEGORIES

    core, client = env
    studios = client().get("/api/state").json()["studios"]
    ids = {s["id"] for s in studios}
    assert ids.isdisjoint(range(101, 107))
    for uid in (107, 138, 144):
        assert uid in ids
        account = client()
        assert account.post("/api/auth", json={"mode": "demo", "id": uid}).status_code == 200
        user = account.get("/api/state").json()["user"]
        assert user["id"] == uid and user["role"] == "studio"
    counts = Counter(c for row in studios for c in row["categories"])
    assert set(counts) == set(CATEGORIES)
    assert all(n >= 3 for n in counts.values())
    public = core.ROOT / "public"
    used = set()
    assert len({row["cover"] for row in studios}) == len(studios)
    for row in studios:
        photos = [row["cover"], *row["gallery"]]
        # 한 스튜디오는 자기 사진만 쓰고 다른 스튜디오와 겹치지 않는다.
        assert len({p.split("/")[-1][:3] for p in photos}) == 1
        assert used.isdisjoint(photos)
        used.update(photos)
        for key in ("workCategories", "workShots", "workNotes", "workTags"):
            assert len(photos) == len(row[key])
        assert row["bio"] and row["detail"] and row["process"] and row["discounts"]
        offered = {rate["specialty"]: rate for rate in row["services"]}
        # 공개한 상품에는 같은 컷 종류로 확인된 사진이 있다.
        assert offered.keys() <= {*row["workShots"]}
        for name, rate in offered.items():
            assert rate["price"] == (10000 if name in ("고스트컷", "마네킹컷") else 8000)
            assert 1 <= rate["maxCuts"] <= 5 and rate["tags"]
        assert set(row["workCategories"]) == set(row["categories"])
        days = [row[key] for key in ("prepDays", "testDays", "editDays")]
        assert min(days) >= 1 and sum(days) == row["leadDays"]
        assert all((public / p.lstrip("/")).is_file() for p in photos)
    assert len(used) == 326

    s = client(1)
    mine = s.get("/api/state").json()["user"]
    body = {
        "activityName": "스튜디오 온도",
        "bio": "소개",
        "services": mine["services"],
        "photo": mine["cover"],
        "gallery": mine["gallery"],
        "categories": ["의류 MEN", "잡화(ACC) MEN"],
        "workCategories": ["의류 MEN", *["잡화(ACC) MEN"] * len(mine["gallery"])],
    }
    for invalid in [
        {"categories": []},
        {"categories": ["의류 MEN", "의류 MEN"]},
        {"categories": [f"분류 {n}" for n in range(9)]},
        {"categories": "의류 MEN"},
        {"workCategories": ["의류 MEN"]},
        {"workCategories": ["의류 MEN", *["아웃도어 MEN"] * len(mine["gallery"])]},
        {"discounts": [{"min": 10, "percent": 10}, {"min": 20, "percent": 5}]},
        {"discounts": [{"min": 1, "percent": 10}]},
        {"discounts": [{"min": 10, "percent": 51}]},
        {"discounts": [{"min": "10", "percent": 5}]},
        {"process": ["같은 단계", "같은 단계"]},
        {"process": [f"{n}단계" for n in range(9)]},
        {"includes": "보정"},
        {"detail": "가" * 1001},
        {"leadDays": 0},
        {"editDays": 0},
        {"workShots": ["고스트컷"]},
        {"workShots": ["없는 상품"] * (1 + len(mine["gallery"]))},
        {"services": [{**mine["services"][0], "maxCuts": 6}]},
        {"services": [{**mine["services"][0], "tags": ["가" * 21]}]},
        {"services": [{**mine["services"][0], "specialty": "의류 누끼컷"}]},
        {"minCuts": 31},
    ]:
        assert s.post("/api/profile", json={**body, **invalid}).status_code == 400
    assert s.post("/api/profile", json=body).status_code == 200
    saved = s.get("/api/state").json()["user"]
    assert saved["category"] == "의류 MEN" and saved["categories"] == [
        "의류 MEN",
        "잡화(ACC) MEN",
    ]
    assert saved["workCategories"] == body["workCategories"]
    assert saved["discounts"] == mine["discounts"]  # 보내지 않은 항목은 유지한다.
    page = {
        "discounts": [{"min": 5, "percent": 3}, {"min": 20, "percent": 12}],
        "detail": "상세 설명",
        "process": ["접수", "촬영"],
        "includes": [],
        "leadDays": None,
        "prepDays": 0,
        "editDays": 4,
        "revisions": 0,
    }
    assert s.post("/api/profile", json={**body, **page}).status_code == 200
    saved = s.get("/api/state").json()["user"]
    assert {key: saved[key] for key in page} == page
    core.init()  # Restart keeps a tester's edits.
    assert s.get("/api/state").json()["user"]["categories"] == [
        "의류 MEN",
        "잡화(ACC) MEN",
    ]
