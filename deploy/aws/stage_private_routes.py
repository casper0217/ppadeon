"""Prepare copies of the company-only relay, without changing a running service."""
from pathlib import Path
from hashlib import sha256
import sys
import shutil

def checked(path, digest):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != digest:
        raise RuntimeError(f"Unexpected base revision: {path}")
    return raw.decode()


def stage(web, relay):
    inner = web / "internal_web.py"
    content = checked(inner, "d141b667337bf50259940388b3e1f982b954e097c0a2300f09e4ec0d47e7f747")
    content = content.replace('@site.get("/{page}")', '''@site.api_route("/", methods=["GET", "HEAD"])
def home():
    return page("")

@site.api_route("/{page}", methods=["GET", "HEAD"])''')
    content = content.replace('{"brand",', '{"","brand",')
    compile(content, str(inner), "exec")
    inner.write_text(content)

    outer = relay / "domain.py"
    content = checked(outer, "fd38ea89b94cc2e616912f2368e3b294b594e072d56ab26d9e17929bef26d1b2")
    content = content.replace("import uvicorn", "import uvicorn\nimport sys\nsys.path.insert(0, str(Path(__file__).resolve().parent))\nimport private_routes as routes")
    content = content.replace("{HOST, DOMAIN}", '{HOST, DOMAIN, "www." + DOMAIN}')
    content = content.replace("or ipaddress.ip_address(req.client.host) not in NETWORK",
        'or (ipaddress.ip_address(req.client.host) not in NETWORK and '
        '(not routes.public_host(host, req.method) or os.getenv("PPA_PUBLIC_HTTPS") != "1"))')
    content = content.replace("headers = {k:v for k,v in h.items() if k in FORWARD}",
        "headers = routes.upstream_headers(h, FORWARD, req.client.host, NETWORK)")
    # The installer API still enforces an active studio role.
    content = content.replace('"downloads","studio-tools"', '"downloads"')
    content = content.replace("elif name != DOMAIN:", 'elif name not in {DOMAIN, "www." + DOMAIN}:')
    content = content.replace('or path.startswith(("/api/admin","/api/social/")) and path != "/api/social/providers"):',
        'or path.startswith("/api/admin")\n        or (path.startswith("/api/social/") and not routes.social_allowed(host, path, req.method))):')
    start = content.index('    if path == "/":')
    end = content.index('    headers = routes.upstream_headers(', start)
    content = content[:start] + '''    if host == "www." + DOMAIN:
        return await RedirectResponse(routes.canonical_target(scope), 308)(scope, receive, send)
    if host != DOMAIN and path == "/api/social/providers":
        return await JSONResponse(dict(google=False,kakao=False,naver=False))(scope,receive,send)
''' + content[end:]
    content = content.replace('    url = httpx.URL(', '''    if path.startswith("/api/social/"):
        routes.add_flow_header(req, headers)
        headers["sec-fetch-site"] = h.get("sec-fetch-site", "same-origin")
    url = httpx.URL(''')
    start = content.index('                    if not loc.startswith("/")')
    end = content.index('\n', start)
    content = content[:start] + '                    if not routes.safe_location(path, loc):' + content[end:]
    content = content.replace('                    if val.startswith("__session="):', '''                    if path.startswith("/api/social/") and val.startswith("ppd_flow="):
                        cookie = routes.FLOW + val[len("ppd_flow"):]
                        if "; secure" not in cookie.lower():
                            cookie += "; Secure"
                        if "; httponly" not in cookie.lower():
                            cookie += "; HttpOnly"
                        out.append((b"set-cookie", cookie.encode("latin1")))
                    if val.startswith("__session="):''')
    if not all(x in content for x in ("routes.social_allowed", "routes.FLOW", "routes.safe_location", "routes.add_flow_header", "routes.upstream_headers", "PPA_PUBLIC_HTTPS")):
        raise RuntimeError("Incomplete proxy patch")
    compile(content, str(outer), "exec")
    shutil.copyfile(Path(__file__).with_name("private_routes.py"), relay / "private_routes.py")
    outer.write_text(content)


if __name__ == "__main__":
    web, relay = (Path(arg).resolve() for arg in sys.argv[1:])
    if web.name != "web-stage-routing" or relay.name != "relay-stage-routing":
        raise SystemExit("Use staging copies only")
    stage(web, relay)
