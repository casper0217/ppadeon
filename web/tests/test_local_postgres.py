"""Mode boundaries should not depend on a running cloud project."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from test_policy import env  # noqa: F401 - registers the shared pytest fixture

# Load backend modules only after the isolated test environment is configured.
pytestmark = pytest.mark.usefixtures("env")


def test_qa_self_signup_and_relogin(monkeypatch, env):
    import server
    from backend import cloud, policy

    _, client = env
    credentials = dict(password="test-only-password", email="existing@example.test")
    signup = dict(mode="join", name="가입 테스트", role="brand", agree=True)
    normal = client().post("/api/auth", json={**credentials, **signup})
    assert normal.status_code == 200 and not normal.json().get("isQA")
    monkeypatch.setattr(policy, "DEMO", False)
    monkeypatch.setattr(cloud, "LOCAL_POSTGRES", True)
    monkeypatch.setattr(cloud, "postgres", lambda: False)
    c = TestClient(server.app, base_url="http://127.0.0.1:8715",
                   client=("127.0.0.1", 1234), headers={"x-ppadeon": "web"})
    assert c.get("/api/state").json()["localQA"]
    assert not c.post("/api/auth", json=dict(credentials, mode="login")).json().get("isQA")
    c.post("/api/auth", json={"mode": "out"})
    for role in ("brand", "studio"):
        cred = dict(credentials, email=f"{role}@example.test")
        payload = dict(signup, **cred, role=role)
        if role == "studio":
            payload["company"] = dict(name=signup["name"], registration="1234567890",
                                      overseas=False, industry="사진·영상 스튜디오", size="1인")
        for invalid in (dict(agree=False), dict(role="admin"), dict(isQA=True),
                        dict(email="team-brand01@qa.ppadeon.example")):
            assert c.post("/api/auth", json={**payload, **invalid}).status_code in (400, 422)
        joined = c.post("/api/auth", json=payload).json()
        assert joined["isQA"] and joined["role"] == role
        assert c.post("/api/auth", json=payload).status_code == 400
        c.post("/api/auth", json={"mode": "out"})
        assert c.post("/api/auth", json=dict(cred, mode="login")).json() == joined
        assert c.get("/api/state").json()["user"]["isQA"]
        c.post("/api/auth", json={"mode": "out"})


def test_local_team_pair_is_a_suggestion_only_for_active_qa(monkeypatch):
    from backend import cloud, operations

    monkeypatch.setattr(cloud, "LOCAL_POSTGRES", True)
    brand = dict(id=7, role="brand", email="team-brand01@qa.ppadeon.example",
                 name="Buyer", active=1, is_qa=1)
    studio = dict(id=9, role="studio", email="team-studio01@qa.ppadeon.example",
                  name="Photo", active=1, is_qa=1, review_status="approved",
                  profile='{"cover":"image"}')
    partner = operations.qa_partner
    assert partner(brand, [studio]) == dict(number="01", name="Photo", id=9)
    assert partner(studio, [brand]) == dict(number="01", name="Buyer")
    for change in [dict(active=0), dict(is_qa=0), dict(role="brand"), dict(profile="{}"),
                   dict(review_status="pending"), dict(email="team-studio02@qa.ppadeon.example")]:
        assert partner(brand, [{**studio, **change}]) == dict(number="01")
    for change in [dict(active=0), dict(is_qa=0), dict(role="admin"),
                   dict(email="brand01@qa.ppadeon.example")]:
        assert partner({**brand, **change}, [studio]) is None
    assert partner(None, [studio]) is None
    monkeypatch.setattr(cloud, "LOCAL_POSTGRES", False)
    assert partner(brand, [studio]) is None


def test_local_database_does_not_change_file_storage(monkeypatch):
    from backend import chatbot, cloud

    monkeypatch.setattr(cloud, "LOCAL_POSTGRES", True)
    monkeypatch.setattr(chatbot, "_dotenv_value", lambda name: "do-not-use")
    assert cloud.postgres() and not cloud.remote_storage()
    assert chatbot._setting("PPA_UNUSED_LOCAL_TEST_KEY") == ""


def test_local_server_scope(monkeypatch):
    from backend import cloud
    from backend.policy import WebPolicy

    monkeypatch.setattr("backend.policy.DEMO", False)

    monkeypatch.setattr(cloud, "LOCAL_POSTGRES", True)
    monkeypatch.setenv("PPA_LAN_HOSTS", "192.168.12.5")
    monkeypatch.setenv("PPA_LOCAL_NETWORK", "192.168.12.0/24")
    app = FastAPI()
    app.add_middleware(WebPolicy)

    @app.get("/profile")
    def profile():
        from fastapi.responses import HTMLResponse
        return HTMLResponse("profile")

    with TestClient(app, client=("192.168.12.17", 8080),
                    base_url="https://192.168.12.5:8715") as c:
        assert c.get("/profile").headers["cache-control"] == "no-store"

    @app.get("/{path:path}")
    def ok(path: str):
        return True

    def status(ip, path="/", scheme="https", host="192.168.12.5"):
        with TestClient(
            app, client=(ip, 8080), base_url=f"{scheme}://{host}:8715"
        ) as c:
            return c.get(path).status_code

    assert status("192.168.12.17") == 200
    assert status("192.168.13.17") == 403
    assert status("192.168.12.17", scheme="http") == 403
    assert status("192.168.12.17", host="127.0.0.1") == 403
    assert status("192.168.12.17", path="/api/admin/qa-login/1") == 403
    assert status("127.0.0.1", "/members", "http", "127.0.0.1") == 200
    monkeypatch.setenv("QA_ADMIN_IP", "192.168.12.17")
    assert status("192.168.12.17", "/admin") == 200
    assert status("192.168.12.18", "/admin") == 403
    for private in ("/members", "/members/1", "/reviews", "/audit", "/api/admin/review"):
        assert status("192.168.12.18", private) == 403
    for public in ("/membership", "/freelance", "/creators", "/freelance-register"):
        assert status("192.168.12.18", public) == 200
    assert status("192.168.12.17", "/api/admin/qa-login/1") == 403
    assert status("192.168.12.17", "/downloads/report") == 403


def test_extra_studio_credentials_are_local_only(monkeypatch):
    from backend import cloud, operations

    def studio(n):
        return {"email": f"studio{n:02}@qa.ppadeon.example", "role": "studio", "is_qa": 1, "pw": "hash"}

    monkeypatch.setattr(cloud, "LOCAL_POSTGRES", True)
    assert all(operations.qa_login(studio(n)) for n in range(1, 47))
    assert not operations.qa_login(studio(47))
    assert not operations.qa_login({**studio(46), "is_qa": 0})
    assert not operations.qa_login({**studio(21), "is_qa": 0})
    monkeypatch.setattr(cloud, "LOCAL_POSTGRES", False)
    assert not operations.qa_login(studio(21))
