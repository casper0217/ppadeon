from urllib.parse import parse_qs, urlsplit

import httpx
from cryptography.fernet import Fernet

from test_chatbot import _clients


def test_pinterest_connection_and_public_board_references(tmp_path, monkeypatch):
    make_client = _clients(tmp_path, monkeypatch)
    from backend import core, pinterest

    brand, other_session, studio, anonymous = (make_client(uid) for uid in (9, 9, 1, None))
    endpoint = "/api/pinterest"
    assert brand.get(endpoint + "/status").json() == {"available": False, "connected": False}
    assert anonymous.get(endpoint + "/status").status_code == 403
    monkeypatch.setenv("PPA_PINTEREST_CLIENT_ID", "test-app")
    monkeypatch.setenv("PPA_PINTEREST_CLIENT_SECRET", "test-secret")
    monkeypatch.setenv("PPA_PINTEREST_REDIRECT_URI", "https://testserver/brand")
    monkeypatch.setenv("PPA_PINTEREST_TOKEN_KEY", Fernet.generate_key().decode())
    for client in (brand, other_session, studio):
        client.base_url = httpx.URL("https://testserver")

    visits = []

    def provider(request):
        visits.append(request.url.path)
        if request.url.path == "/v5/oauth/token":
            assert request.method == "POST"
            assert request.headers["authorization"].startswith("Basic ")
            assert parse_qs(request.content.decode()) == {
                "grant_type": ["authorization_code"], "code": ["approved"],
                "redirect_uri": ["https://testserver/brand"],
            }
            return httpx.Response(200, json={"access_token": "test-access", "expires_in": 3600})
        assert request.headers["authorization"] == "Bearer test-access"
        if request.url.path == "/v5/boards":
            assert request.url.params["privacy"] == "PUBLIC"
            if request.url.params.get("bookmark"):
                assert request.url.params["bookmark"] == "next+page"
                return httpx.Response(200, json={"items": []})
            return httpx.Response(200, json={"items": [
                {"id": "10", "name": "제품 촬영", "privacy": "PUBLIC"},
                {"id": "20", "name": "비밀 보드", "privacy": "SECRET"},
            ], "bookmark": "next+page"})
        if request.url.path == "/v5/boards/10":
            return httpx.Response(200, json={"privacy": "PUBLIC"})
        if request.url.path == "/v5/boards/20":
            return httpx.Response(200, json={"privacy": "SECRET"})
        assert request.url.path == "/v5/boards/10/pins"
        return httpx.Response(200, json={"items": [
            {"id": "31", "title": "제품 사진",
             "media": {"images": {"400x300": {"url": "https://i.pinimg.com/ref.jpg"}}}},
            {"id": "32", "media": {"images": {"400x300": {"url": "https://example.com/ref.jpg"}}}},
        ]})

    original_client = httpx.Client
    monkeypatch.setattr(pinterest.httpx, "Client",
                        lambda **kwargs: original_client(transport=httpx.MockTransport(provider), **kwargs))

    assert studio.post(endpoint + "/connect", json={}).status_code == 403
    started = brand.post(endpoint + "/connect", json={})
    assert started.status_code == 200
    redirect = urlsplit(started.json()["url"])
    params = parse_qs(redirect.query)
    assert redirect.netloc == "www.pinterest.com"
    assert params["scope"] == ["boards:read,pins:read"]
    assert params["redirect_uri"] == ["https://testserver/brand"]
    callback = {"state": params["state"][0], "code": "approved"}
    assert other_session.post(endpoint + "/complete", json=callback).status_code == 400
    assert brand.post(endpoint + "/complete", json={**callback, "state": "invalid"}).status_code == 400
    assert not visits
    assert brand.post(endpoint + "/complete", json=callback).json() == {"connected": True}
    assert brand.post(endpoint + "/complete", json=callback).status_code == 400
    with core.transaction() as db:
        row = db.execute("SELECT access_token FROM pinterest_sessions").fetchone()
        assert row["access_token"] != "test-access"

    assert other_session.get(endpoint + "/boards").status_code == 401
    assert brand.get(endpoint + "/boards").json() == {
        "items": [{"id": "10", "name": "제품 촬영"}], "cursor": "next+page",
    }
    assert brand.get(endpoint + "/boards", params={"cursor": "next+page"}).json() == {"items": [], "cursor": None}
    assert brand.get(endpoint + "/boards/20/pins").status_code == 403
    assert "/v5/boards/20/pins" not in visits
    assert brand.get(endpoint + "/boards/10/pins").json() == {"items": [
        {"id": "31", "title": "제품 사진", "image": "https://i.pinimg.com/ref.jpg",
         "link": "https://www.pinterest.com/pin/31/"},
        {"id": "32", "title": "Pinterest 핀", "image": None, "link": "https://www.pinterest.com/pin/32/"},
    ], "cursor": None}
    assert brand.post(endpoint + "/disconnect", json={}).json() == {"connected": False}
    assert brand.get(endpoint + "/boards/10/pins").status_code == 401

    brand.post(endpoint + "/connect", json={}).raise_for_status()
    brand.post("/api/auth", json={"mode": "out"}).raise_for_status()
    with core.transaction() as db:
        assert db.execute("SELECT 1 FROM pinterest_sessions").fetchone() is None
