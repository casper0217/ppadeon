"""Validate edge rules without AWS access."""
from pathlib import Path
from runpy import run_path

import pytest
from ipaddress import ip_network

rules = run_path(str(Path(__file__).resolve().parents[2] / "deploy/aws/private_routes.py"))


def test_office_marker_comes_from_socket_only():
    headers = {"x-ppa-office": "1", "x-forwarded-for": "192.0.2.1", "accept": "text/html"}
    network = ip_network("192.0.2.1/32")
    forward = rules["upstream_headers"]
    assert forward(headers, {"accept"}, "192.0.2.2", network) == {"accept": "text/html"}
    assert forward({}, {"accept"}, "192.0.2.1", network) == {"x-ppa-office": "1"}


def test_public_alias_only_for_navigation():
    check = rules["public_host"]
    assert check("ppadeon.com", "POST")
    assert check("www.ppadeon.com", "GET")
    assert check("www.ppadeon.com", "HEAD")
    assert not check("www.ppadeon.com", "POST")
    assert not check("www.ppadeon.com.invalid", "GET")
    assert not check("other.invalid", "GET")


def test_alias_keeps_encoded_path_and_query():
    scope = {"raw_path": b"/explore/%EC%82%AC", "query_string": b"a=1&a=2&b=x%2By"}
    assert rules["canonical_target"](scope) == "https://ppadeon.com/explore/%EC%82%AC?a=1&a=2&b=x%2By"


@pytest.mark.parametrize("provider", ["google", "kakao", "naver"])
def test_only_provider_authorization_can_redirect_off_site(provider):
    path = f"/api/social/{provider}/start"
    location = rules["PROVIDERS"][provider] + "?state=test"
    allowed = rules["social_allowed"]
    assert allowed("ppadeon.com", path, "GET")
    assert not allowed("other.invalid", path, "GET")
    assert not allowed("ppadeon.com", path, "POST")
    safe = rules["safe_location"]
    assert safe(path, location)
    assert safe(path, "/brand#123")
    assert not safe("/login", location)
    assert not safe(path, "https://accounts.google.com.evil.invalid/?")
    assert not safe(path, "//other.invalid")
    assert not safe(path, "/\\other.invalid")
