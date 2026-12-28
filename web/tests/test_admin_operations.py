from io import BytesIO
from PIL import Image
from test_policy import env


def test_qa_projects_link_only_matching_test_accounts(env):
    core, client = env
    brand, studio, admin = client(9), client(1), client(10)
    payload = dict(action="new", title="QA", studio=1, cuts="Front,Back",
                   budget="QA", criteria="Test", sample="2099-01-01",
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
        services=[dict(specialty="의류누끼컷", price=9000, unit="컷")],
    )
    assert s.post("/api/profile", json=profile).status_code == 200
    assert guest.get(photo).status_code == 403
    assert admin.get(photo).status_code == 200
    assert not any(r["id"] == 1 for r in guest.get("/api/state").json()["studios"])
    assert brand.post("/api/bookmark", json={"id": 1, "saved": True}).status_code == 400
    body = dict(id=1, decision="approved", version=1)
    for c in [guest, brand, s]:
        assert c.post("/api/admin/review", json=body).status_code == 403
        assert c.post("/api/admin/visibility", json={}).status_code == 403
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
