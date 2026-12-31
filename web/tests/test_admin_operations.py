from io import BytesIO
from types import SimpleNamespace
from PIL import Image
from test_policy import env


def test_qa_pair_keeps_owner_cut_status_private(env, monkeypatch):
    from backend import cuts, operations

    core, client = env
    brand, studio = client(9), client(1)
    # Exercise local QA pairing while keeping database access on the test fixture.
    monkeypatch.setattr(operations, "cloud", SimpleNamespace(LOCAL_POSTGRES=True, AWS=False, DEMO_POSTGRES=False))
    profile = dict(
        cover="/api/photo/coat.jpg",
        workShots=["고스트컷"],
        services=[dict(specialty=name, price=10000) for name in ("고스트컷", "옷걸이컷")],
    )
    with core.transaction() as db:
        db.execute("UPDATE users SET is_qa=1, email='team-brand01@qa.ppadeon.example' WHERE id=9")
        db.execute(
            "UPDATE users SET is_qa=1, email='team-studio01@qa.ppadeon.example', profile=? WHERE id=1",
            (core.encode(profile),),
        )

    owner = studio.get("/api/state").json()
    buyer = brand.get("/api/state").json()
    assert owner["qaPartner"]["name"] == buyer["user"]["name"]
    assert buyer["qaPartner"]["id"] == owner["user"]["id"]
    assert [s["status"] for s in owner["user"]["services"]] == [cuts.OPEN, cuts.NO_PHOTO]
    listing = next(row for row in buyer["studios"] if row["id"] == owner["user"]["id"])
    assert [s["specialty"] for s in listing["services"]] == ["고스트컷"]
    assert "status" not in listing["services"][0]


def test_qa_projects_link_only_matching_test_accounts(env):
    core, client = env
    brand, studio, admin = client(9), client(1), client(10)
    payload = dict(action="new", title="QA", studio=1, cuts="Front,Back",
                   budget="500000", criteria="Test", sample="2099-01-01",
                   shoot="2099-01-02", due="2099-01-03")
    with core.transaction() as db:
        db.execute("UPDATE users SET is_qa=1 WHERE id=1")
    assert brand.post("/api/job", json={**payload, "isQA": True}).status_code == 403
    with core.transaction() as db:
        db.execute("UPDATE users SET is_qa=1 WHERE id=9")
    assert brand.post("/api/job", json={**payload, "studio": 2}).status_code == 403
    assert brand.post("/api/job", json=payload).status_code == 200
    a = brand.get("/api/state").json()
    s = studio.get("/api/state").json()
    assert a["user"]["isQA"] and s["user"]["isQA"]
    assert a["jobs"][0]["id"] == s["jobs"][0]["id"]
    assert a["jobs"][0]["sid"] == s["user"]["id"]
    summary = admin.get("/api/state").json()["summary"]
    assert (summary[0]["brand"], summary[0]["studio"]) == (9, 1)
    assert summary[0]["due"] is None
    assert "summary" not in a and "summary" not in s


def test_admin_tracking_excludes_private_content_and_unconfirmed_deadlines(env):
    from backend.operations import project_summary

    doc = dict(title="촬영", due="2030-01-04", quotes=[{"due": "2030-01-06", "terms": "비공개"}],
               files=["private.jpg"], deliveries=["private.zip"], criteria="private")
    for status, due in [
        ("재견적 요청", None), ("견적 검토", None), ("철회", None),
        ("샘플 검토", "2030-01-06"), ("본 촬영", "2030-01-06"),
    ]:
        result = project_summary(dict(id=12, brand=9, studio=1, doc=dict(doc, status=status)))
        assert result == dict(id=12, brand=9, studio=1, status=status, due=due)


def test_review_is_private_until_approval(env, monkeypatch):
    monkeypatch.setenv("PPA_ADMIN_OPS", "1")
    _, client = env
    s, admin, guest, brand = client(1), client(10), client(), client(9)
    buf = BytesIO()
    Image.new("RGB", (40, 50)).save(buf, "PNG")
    photo = s.post("/api/upload", files={"file": ("item.png", buf.getvalue())}).json()
    profile = dict(
        photo=photo,
        activityName="사진실",
        category="상의",
        bio="소개",
        gallery=[],
        services=[dict(specialty="바닥컷", price=9000, unit="컷")],
    )
    assert s.post("/api/profile", json=profile).status_code == 200
    assert guest.get(photo).status_code == 403
    assert guest.get("/api/studios/1").status_code == 404
    assert admin.get(photo).status_code == 200
    assert not any(r["id"] == 1 for r in guest.get("/api/state").json()["studios"])
    assert brand.post("/api/bookmark", json={"id": 1, "saved": True}).status_code == 400
    body = dict(id=1, decision="approved", version=1)
    for c in [guest, brand, s]:
        assert c.post("/api/admin/review", json=body).status_code == 403
    for client in [guest, brand, s, admin]:
        assert "examples" not in client.get("/api/state").json()
        assert client.post("/api/admin/visibility", json={}).status_code in (404, 405)
    assert (
        admin.post(
            "/api/admin/review", json=dict(body, decision="returned")
        ).status_code
        == 400
    )
    assert (
        admin.post(
            "/api/admin/review",
            json=dict(body, decision="returned", reason="사진 보완"),
        ).status_code
        == 200
    )
    assert s.get("/api/state").json()["profileOptions"]["reason"] == "사진 보완"
    assert s.post("/api/profile", json=profile).status_code == 200
    assert admin.post("/api/admin/review", json=body).status_code == 400
    assert (
        admin.post("/api/admin/review", json=dict(body, version=2)).status_code == 200
    )
    assert guest.get(photo).status_code == 200
    assert any(r["id"] == 1 for r in guest.get("/api/state").json()["studios"])
    assert brand.post("/api/bookmark", json={"id": 1, "saved": True}).status_code == 200
    assert len(admin.get("/api/state").json()["logs"]) == 2


def test_account_metadata_is_admin_only(env):
    _, client = env
    b, admin = client(), client(10)
    cred = dict(email="qa@example.test", password="local-testing-1234")
    uid = b.post(
        "/api/auth", json=dict(cred, mode="join", role="brand", agree=True, name="QA")
    ).json()["id"]
    b.post("/api/auth", json=dict(cred, mode="login"))
    member = next(r for r in admin.get("/api/state").json()["users"] if r["id"] == uid)
    assert member["provider"] == "email" and 0 < member["joined"] < member["lastLogin"]
    assert not {"email", "pw", "subject"} & member.keys()
    state = b.get("/api/state").json()
    assert "users" not in state and "lastLogin" not in state["user"]


def test_qa_login_requires_admin_reauth_and_current_password(env, monkeypatch, tmp_path):
    import json
    from backend import accounts, cloud

    core, client = env
    admin, studio, guest = client(10), client(1), client()
    login = "studio01@qa.ppadeon.example"
    password = "only-for-this-test"
    admin_password = "only-for-test-admin"
    vault = tmp_path / "logins.json"
    vault.write_text(json.dumps({login: password, "other": "not-returned"}))
    monkeypatch.setattr(accounts, "QA_LOGINS", vault)
    with core.transaction() as db:
        db.execute("UPDATE users SET pw=? WHERE id=10", (core.hasher.hash(admin_password),))
        db.execute("UPDATE users SET is_qa=1, email=?, pw=? WHERE id=1",
                   (login, core.hasher.hash(password)))
    state = admin.get("/api/state")
    members = state.json()["users"]
    assert [u["qaLogin"] for u in members if "qaLogin" in u] == [login]
    assert password not in state.text and login not in guest.get("/api/state").text
    assert login not in studio.get("/api/state").text
    route = "/api/admin/qa-login/1"
    body = {"password": admin_password}
    assert admin.post(route, json=body).status_code == 403
    # Simulate Cloud policy but keep the isolated SQLite fixture.
    monkeypatch.setattr(cloud, "postgres", lambda: False)
    monkeypatch.setattr(cloud, "CLOUD", True)
    monkeypatch.setattr(cloud, "ORIGIN", "https://test.invalid")
    attempts = []
    monkeypatch.setattr(accounts, "throttle", lambda req, key: attempts.append(key))
    for c in (guest, studio, admin):
        c.headers["Origin"] = cloud.ORIGIN
    for c in (guest, studio):
        assert c.post(route, json=body).status_code == 403
    assert admin.post(route, json={"password": "wrong"}).status_code == 403
    assert admin.post("/api/admin/qa-login/2", json=body).status_code == 403
    result = admin.post(route, json=body)
    assert result.json() == {"password": password}
    assert result.headers["cache-control"] == "no-store"
    assert attempts == ["qa-login:10"] * 3
    with core.transaction() as db:
        logs = db.execute("SELECT msg FROM logs").fetchall()
        assert len(logs) == 1 and "#1" in logs[0]["msg"]
        assert all(v not in logs[0]["msg"] for v in [password, admin_password, login])
        db.execute("UPDATE users SET active=0 WHERE id=1")
    assert admin.post(route, json=body).status_code == 403
    with core.transaction() as db:
        db.execute("UPDATE users SET active=1, is_qa=0 WHERE id=1")
    assert admin.post(route, json=body).status_code == 403
    with core.transaction() as db:
        db.execute("UPDATE users SET is_qa=1, pw=? WHERE id=1", (core.hasher.hash("changed"),))
    assert admin.post(route, json=body).status_code == 409
    vault.unlink()
    assert admin.post(route, json=body).status_code == 409
