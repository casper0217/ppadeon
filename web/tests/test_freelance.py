import time
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

import test_policy
from PIL import Image
from test_board import bid, brief, day

env = test_policy.env


def test_social_member_uses_same_membership_flow(env):
    # Start at the provider callback boundary with a synthetic, one-use signup.
    from backend import social

    core, client = env
    person = client()
    token = "demo-registration-fixture"
    with core.transaction() as db:
        db.execute(
            "INSERT INTO social_flows VALUES(?,?,?,?,?,?)",
            (social.digest(token), "kakao", None, "brand", "mock-member", time.time()+120),
        )
    person.cookies.set(social.COOKIE, token)
    signup = {"role": "member", "name": "가입자", "agree": True}
    response = person.post("/api/social/complete", json=signup)
    response.raise_for_status()
    assert response.json()["onboarding"]
    person.post("/api/membership", json={"kind": "freelancer"}).raise_for_status()
    assert person.get("/api/state").json()["user"]["memberType"] == "freelancer"
    assert person.post("/api/social/complete", json=signup).status_code == 403


def register(account):
    response = account.post(
        "/api/auth",
        json={
            "mode": "join",
            "role": "member",
            "agree": True,
            "name": "개인 계정",
            "email": "independent@example.test",
            "password": "test-only-passphrase",
        },
    )
    response.raise_for_status()
    assert response.json()["onboarding"]
    return response.json()["id"]


def test_choose_membership_once(env):
    _, client = env
    person = client()
    register(person)
    assert person.post("/api/board", json=brief()).status_code == 403
    assert person.post("/api/membership", json={"kind": "business"}).status_code == 400
    assert person.post("/api/membership", json={"kind": "admin"}).status_code == 422
    assert (
        client(9).post("/api/membership", json={"kind": "freelancer"}).status_code
        == 409
    )

    def choose(kind):
        return person.post("/api/membership", json={"kind": kind})

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(choose, ["brand", "freelancer"]))
    assert len([r for r in results if r.is_success]) == 1
    assert all(r.status_code in [200, 403, 409] for r in results)
    user = person.get("/api/state").json()["user"]
    assert not user.get("onboarding")
    assert user["memberType"] == next(
        r.json()["memberType"] for r in results if r.is_success
    )


def test_freelance_registration_and_review(env, monkeypatch):
    monkeypatch.setenv("PPA_ADMIN_OPS", "1")
    core, client = env
    person, brand, admin = client(), client(9), client(10)
    uid = register(person)
    person.post("/api/membership", json={"kind": "freelancer"}).raise_for_status()
    with core.transaction() as db:
        assert not db.execute("SELECT 1 FROM companies WHERE uid=?", (uid,)).fetchone()
    post = brand.post("/api/board", json=brief()).json()
    target = f"/api/board/{post}/apply"
    assert person.post(target, json=bid()).status_code == 403
    photo = BytesIO()
    Image.new("RGB", (42, 50)).save(photo, "PNG")
    path = person.post(
        "/api/upload", files={"file": ("work.png", photo.getvalue())}
    ).json()
    profile = {
        "photo": path,
        "activityName": "스틸앤드",
        "bio": "잡화 촬영 및 연출",
        "services": [{"specialty": "연출컷", "unit": "건", "price": 80000}],
        "city": "서울",
        "category": "잡화(ACC) WOMEN",
    }
    details = {
        "group": "제품 촬영",
        "duty": "제품 사진가",
        "team": "개인",
        "experience": "1~3년",
        "workplace": "스튜디오 촬영",
        "schedule": "정기 협업",
        "available": day(3),
        "private": "not for display",
    }
    for issue in [
        {"duty": "리터처"},
        {"team": "팀"},
        {"available": "invalid"},
        {"workplace": "other"},
    ]:
        assert (
            person.post(
                "/api/profile", json={**profile, "freelance": {**details, **issue}}
            ).status_code
            == 400
        )
    assert person.post("/api/profile", json=profile).status_code == 400
    person.post(
        "/api/profile", json={**profile, "freelance": details}
    ).raise_for_status()
    assert person.post(target, json=bid()).status_code == 403
    assert not any(s["id"] == uid for s in brand.get("/api/state").json()["studios"])
    member = next(a for a in admin.get("/api/state").json()["users"] if a["id"] == uid)
    assert member["review"] == "pending"
    admin.post(
        "/api/admin/review",
        json={"id": uid, "version": member["version"], "decision": "approved"},
    ).raise_for_status()
    published = next(
        s for s in brand.get("/api/state").json()["studios"] if s["id"] == uid
    )
    assert published["freelance"]["duty"] == "제품 사진가"
    assert "private" not in published["freelance"]
    offer = person.post(target, json=bid()).json()
    brand.post(f"/api/board/{post}/select", json={"bid": offer}).raise_for_status()
    assert person.get("/api/state").json()["jobs"][0]["sid"] == uid
    assert person.post("/api/membership", json={"kind": "brand"}).status_code == 403
