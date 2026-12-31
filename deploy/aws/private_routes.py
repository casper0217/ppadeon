"""Routing rules for the EC2 HTTPS relay."""
from ipaddress import ip_address
import re

CANONICAL = "ppadeon.com"
FLOW = "__Host-ppadeonFlow"
PROVIDERS = {
    "google": "https://accounts.google.com/o/oauth2/v2/auth",
    "kakao": "https://kauth.kakao.com/oauth/authorize",
    "naver": "https://nid.naver.com/oauth2.0/authorize",
}


def public_host(host, method):
    # The relay redirects the alias before forwarding any request to the app.
    return host == CANONICAL or (
        host == "www." + CANONICAL and method in ("GET", "HEAD")
    )


def upstream_headers(headers, allowed, peer, network):
    # Never pass through client-provided trust markers or forwarding headers.
    out = {k: v for k, v in headers.items() if k in allowed and k != "x-ppa-office"}
    if ip_address(peer) in network:
        out["x-ppa-office"] = "1"
    return out


def social_allowed(host, path, method):
    if path == "/api/social/providers":
        return method == "GET"
    if host != CANONICAL:
        return False
    if path == "/api/social/complete":
        return method == "POST"
    return method == "GET" and any(
        path in (f"/api/social/{name}/start", f"/api/social/{name}/callback")
        for name in PROVIDERS
    )


def safe_location(path, location):
    if "\\" in location or any(ord(c) < 32 for c in location):
        return False
    if location.startswith("/") and not location.startswith("//"):
        return True
    return any(
        path == f"/api/social/{name}/start" and location.startswith(url + "?")
        for name, url in PROVIDERS.items()
    )


def add_flow_header(request, headers):
    flow = request.cookies.get(FLOW, "")
    if re.fullmatch("[a-zA-Z0-9_-]{20,180}", flow):
        headers["cookie"] = (headers["cookie"] + "; " if "cookie" in headers else "") + "ppd_flow=" + flow


def canonical_target(scope):
    path = scope["raw_path"].decode("ascii")
    query = scope["query_string"].decode("ascii")
    return "https://" + CANONICAL + path + ("?" + query if query else "")
