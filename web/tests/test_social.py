from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from test_policy import env as env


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


def test_report_private(env):
    _, client = env
    assert client().get("/downloads/ppadeon-v2.4.html").status_code == 404
