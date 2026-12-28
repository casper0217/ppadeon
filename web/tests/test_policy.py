import hashlib
from contextlib import closing
from datetime import date
from io import BytesIO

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
        budget="협의",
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
        "services": [{"specialty": "의류 누끼컷", "price": 123, "unit": "컷"}],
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
    assert len(s.get("/api/state").json()["profileOptions"]["specialties"]) == 4
    buf = BytesIO()
    Image.new("RGB", (24, 24)).save(buf, format="PNG")
    photo = s.post("/api/upload", files={"file": ("work.png", buf.getvalue())}).json()
    cut = {"specialty": "의류 누끼컷", "price": "15000", "unit": "컷"}
    video = {"specialty": "고스트컷", "price": 150000, "unit": "컷"}
    options = {"maxCuts": 5, "tags": []}
    profile = {
        "activityName": "  여름 사진관  ",
        "bio": "가" * 300,
        "category": "패션",
        "photo": photo,
        "services": [video, cut],
        "price": 1,
    }
    for invalid in [
        {"activityName": " "},
        {"activityName": "법인비공개"},
        {"activityName": "x" * 41},
        {"bio": "가" * 301},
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
    assert row["name"] == "여름 사진관" and row["price"] == 15000
    assert (
        row["services"] == [{**video, **options}, {**cut, "price": 15000, **options}]
        and row["bio"] == profile["bio"]
    )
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
        and user["services"] == [{**video, **options}]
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
    counts = Counter(c for row in studios for c in row["categories"])
    assert set(counts) == set(CATEGORIES)
    assert all(n >= 8 for n in counts.values())
    public = core.ROOT / "public"
    assert len({row["cover"] for row in studios}) == len(studios)
    for row in studios:
        photos = [row["cover"], *row["gallery"]]
        assert 5 <= len(photos) <= 12
        assert len(photos) == len(row["workCategories"]) == len(row["workShots"])
        assert row["bio"] and row["detail"] and row["process"] and row["discounts"]
        offered = {rate["specialty"]: rate for rate in row["services"]}
        # 상품마다 그 상품으로 찍은 서로 다른 예시가 여러 장 있다.
        assert len(set(photos)) == len(photos)
        shots = Counter(row["workShots"])
        assert offered.keys() == shots.keys() and min(shots.values()) >= 3
        for name, rate in offered.items():
            assert rate["price"] == (8000 if "누끼컷" in name else 10000)
            assert 1 <= rate["maxCuts"] <= 5 and rate["tags"]
        assert set(row["workCategories"]) == set(row["categories"])
        days = [row[key] for key in ("prepDays", "testDays", "editDays")]
        assert min(days) >= 1 and sum(days) == row["leadDays"]
        assert all((public / p.lstrip("/")).is_file() for p in photos)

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
        {"services": [{**mine["services"][0], "specialty": "모델컷"}]},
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
