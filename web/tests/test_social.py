from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from test_policy import env as env


def test_local_qa_settings(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "localqa"))
    from social_settings import qa_settings

    path = tmp_path / ".env"
    assert qa_settings(path) == {}
    expected = {
        f"PPA_{provider}_CLIENT_{field}": "test=val"
        for provider in ("GOOGLE", "KAKAO", "NAVER")
        for field in ("ID", "SECRET")
    }
    expected["SERPAPI_API_KEY"] = "qa-test-key"
    path.write_text(
        "\n".join(f'{key} = "{value}" # comment' for key, value in expected.items())
        + "\nexport PPA_NAVER_CLIENT_ID=test=val\nPPA_PUBLIC_URL=https://invalid.test"
        + "\nOPENAI_API_KEY=ignored\nPPA_CLOUD=1\nPPA_TARGET=aws\nPPA_ADMIN_PASSWORD=test"
        + "\nSUPABASE_SECRET_KEY=ignored\nPPA_GOOGLE_CLIENT_ID_EXTRA=test",
        encoding="utf-8-sig",
    )
    assert qa_settings(path) == expected


@pytest.mark.parametrize("provider", ["google", "kakao", "naver"])
def test_social(env, provider, monkeypatch):
    from backend import social

    _, client = env
    c = client()
    monkeypatch.setattr(social, "BASE", "https://testserver")
    c.base_url = "https://testserver"
    for key in ("ID", "SECRET"):
        monkeypatch.setenv(f"PPA_{provider.upper()}_CLIENT_{key}", "fake")
    _, token, profile = social.PROVIDERS[provider]

    def mock(req):
        if str(req.url) == token:
            assert req.method == "POST"
            assert parse_qs(req.content.decode())["redirect_uri"] == [
                f"https://testserver/api/social/{provider}/callback"
            ]
            return httpx.Response(200, json={"access_token": "sample"})
        assert (
            str(req.url) == profile and req.headers["authorization"] == "Bearer sample"
        )
        return httpx.Response(
            200,
            json={
                "google": {"sub": "g"},
                "naver": {"response": {"id": "n"}},
                "kakao": {"id": 12},
            }[provider],
        )

    original = httpx.Client
    monkeypatch.setattr(
        social.httpx,
        "Client",
        lambda **kw: original(transport=httpx.MockTransport(mock), **kw),
    )

    def get(path):
        return c.get("/api/social/" + provider + path, follow_redirects=False).headers[
            "location"
        ]

    def begin():
        url = urlsplit(get("/start?role=studio"))
        assert url.scheme == "https"
        return "/callback?code=test&state=" + parse_qs(url.query)["state"][0]

    path = begin()
    assert get(path + "x") == "/login?social=failed"
    assert get(path) == "/signup?role=studio"
    assert get(path) == "/login?social=failed"
    payload = dict(name="테스트", role="studio", agree=True)
    assert (
        c.post("/api/social/complete", json={**payload, "role": "admin"}).status_code
        >= 400
    )
    assert c.post("/api/social/complete", json=payload).json()["role"] == "studio"
    assert c.post("/api/social/complete", json=payload).status_code == 403
    c.post("/api/auth", json={"mode": "out"})
    assert get(begin()) == "/studio"
    admin = client(10)
    members = admin.get("/api/state").json()["users"]
    account = next(a for a in members if a["provider"] == provider)
    assert account["joined"] and account["lastLogin"] >= account["joined"]
    assert "subject" not in account


def test_qa_lan_social(env, monkeypatch):
    import server
    from backend import cloud, policy, social
    from fastapi.testclient import TestClient

    origin = "https://192.168.0.186:8715"
    monkeypatch.setattr(policy, "DEMO", False)
    monkeypatch.setattr(cloud, "LOCAL_POSTGRES", True)
    monkeypatch.setattr(cloud, "postgres", lambda: False)
    monkeypatch.setattr(social, "BASE", "http://127.0.0.1:8715")
    monkeypatch.setenv("PPA_LAN_HOSTS", "192.168.0.186")
    monkeypatch.setenv("PPA_LOCAL_NETWORK", "192.168.0.0/24")
    c = TestClient(server.app, base_url=origin, client=("192.168.0.45", 1122), follow_redirects=False)
    for key in social.PROVIDERS:
        monkeypatch.setenv(f"PPA_{key.upper()}_CLIENT_ID", "test")
        monkeypatch.setenv(f"PPA_{key.upper()}_CLIENT_SECRET", "test")
    assert c.get("/api/social/google/start").headers["location"] == "/login?social=google_lan"
    assert c.get("https://192.168.0.85:8715/api/social/naver/start").status_code == 403
    for provider in ("kakao", "naver"):
        path = f"/api/social/{provider}"
        response = c.get(path + "/start", headers={"x-forwarded-host": "invalid.test"})
        assert "Secure" in response.headers["set-cookie"]
        params = parse_qs(urlsplit(response.headers["location"]).query)
        assert params["redirect_uri"] == [origin + path + "/callback"]
        with monkeypatch.context() as patch:
            def identity(name, code, state, base):
                assert name == provider and base == origin
                return "mock-user"

            patch.setattr(social, "identity", identity)
            result = c.get(path + "/callback", params={"code": "test", "state": params["state"][0]})
            assert result.headers["location"] == "/signup?role=brand"
            assert "Secure" in result.headers["set-cookie"]
            completed = c.post("/api/social/complete", headers={"x-ppadeon": "web"},
                               json={"role": "brand", "name": "가입 테스트", "agree": True})
            assert completed.status_code == 200 and completed.json()["isQA"]
            c.post("/api/auth", headers={"x-ppadeon": "web"}, json={"mode": "out"})


def test_report_private(env):
    _, client = env
    assert client().get("/downloads/ppadeon-v2.4.html").status_code == 404
