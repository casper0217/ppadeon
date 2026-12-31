"""Validate edge rules without AWS access."""
from pathlib import Path
from runpy import run_path

import pytest

rules = run_path(str(Path(__file__).resolve().parents[2] / "deploy/aws/private_routes.py"))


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
