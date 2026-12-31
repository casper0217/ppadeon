"""No shared data or provider calls."""
import pytest
from test_policy import env  # noqa: F401


def test_routes_and_missing_static_files(env, monkeypatch):
    from starlette.responses import Response
    import server
    # A clean backend-only checkout has no built React bundle.
    def document(path, headers):
        assert path.name == "index.html"
        return Response("app", headers=headers, media_type="text/html")
    monkeypatch.setattr(server, "FileResponse", document)
    _, client = env
    c = client()
    for path in ("", "brand", "studio", "studios", "explore", "freelance", "creators",
                 "board", "business", "guide", "login", "signup", "admin", "product", "projects"):
        response = c.get("/" + path + "?utm_source=qa", follow_redirects=False)
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/html")
        assert response.headers["cache-control"] == "no-store"
    for path in ("/api/missing", "/photos/missing", "/assets/missing.js"):
        assert c.get(path).status_code == 404


@pytest.mark.parametrize("role", ["studio", "brand"])
def test_internal_qa_session(env, monkeypatch, role):
    from backend import cloud, aws_store
    core, client = env
    c = client()
    creds = dict(email=f"team-{role}01@qa.ppadeon.example", password="local-example-2026")
    assert c.post("/api/auth", json=dict(mode="join", role=role, name="Test", agree=True, **creds)).status_code == 200
    c.post("/api/auth", json={"mode": "out"})
    with core.transaction() as db:
        db.execute("UPDATE users SET is_qa=1 WHERE email=?", (creds["email"],))
    monkeypatch.setattr(cloud, "AWS", True)
    monkeypatch.setattr(aws_store, "admin_ips", lambda: set())
    monkeypatch.delenv("PPA_INTERNAL_QA_LOGIN", raising=False)
    def login(**values):
        return c.post("/api/auth", json={**creds, "mode": "login", **values})
    assert login().status_code == 403
    monkeypatch.setenv("PPA_INTERNAL_QA_LOGIN", "1")
    monkeypatch.delenv("PPA_INTERNAL_TEAM_LOGIN", raising=False)
    from types import SimpleNamespace
    from starlette.datastructures import Headers
    c.headers["x-ppa-office"] = "1"
    office = SimpleNamespace(headers=Headers(c.headers))
    assert login().status_code == 403
    assert core.aws_account_allowed(dict(role=role, active=1, is_qa=1, email=f"{role}01@qa.ppadeon.example"), office)
    monkeypatch.setenv("PPA_INTERNAL_TEAM_LOGIN", "1")
    assert login(password="invalid-secret").status_code == 403
    assert login(mode="admin").status_code == 403
    assert login().status_code == 200
    assert c.get("/api/state").json()["user"]["isQA"]
    assert c.post("/api/admin/qa-login/1").status_code == 403
    assert not core.aws_account_allowed(dict(role="admin", active=1, is_qa=1), office)
    assert not core.aws_account_allowed(dict(role=role, active=1, is_qa=1, email="other@example.test"), office)
    assert not core.aws_account_allowed(dict(role=role, active=0, is_qa=1), office)
    del c.headers["x-ppa-office"]
    assert c.get("/api/state").status_code == 403
    if role == "brand":
        monkeypatch.setattr("backend.chatbot._check_rate_limit", lambda *_: pytest.fail("QA reached chatbot"))
        assert c.post("/api/chatbot", json={"message": "test"}).status_code == 403
    assert login().status_code == 403
    c.headers["x-ppa-office"] = "1"
    assert c.get("/api/state").status_code == 200
    monkeypatch.delenv("PPA_INTERNAL_QA_LOGIN")
    assert c.get("/api/state").status_code == 403


def test_social_origin_is_not_client_controlled(monkeypatch):
    from backend import cloud, social
    monkeypatch.setattr(cloud, "AWS", True)
    monkeypatch.setattr(cloud, "CLOUD", True)
    monkeypatch.setattr(social, "BASE", "https://localhost")
    monkeypatch.setenv("PPA_SOCIAL_ORIGIN", "https://ppadeon.com")
    for name in social.PROVIDERS:
        assert social.redirect(name, social.login_origin(None)) == f"https://ppadeon.com/api/social/{name}/callback"
    monkeypatch.setenv("PPA_SOCIAL_ORIGIN", "https://bad.invalid")
    assert social.login_origin(None) == "https://localhost"
