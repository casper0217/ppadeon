"""One QA site on two explicit interfaces. Only the LAN listener uses TLS."""

import asyncio
import ipaddress
import os
import shutil
import subprocess
import sys

from database import HOME, MEDIA, ROOT, migrate, start_db
from social_settings import qa_settings

STOP = HOME / "stop"
PORT = 8715


def run_qa(address):
    # Windows Proactor can raise WinError 10054 in shutdown() after the
    # peer has already reset the connection. Use selector sockets for
    # this small Windows QA service only, without filtering other errors.
    asyncio.run(run(address), loop_factory=asyncio.SelectorEventLoop)


def certificate(ip):
    openssl = shutil.which("openssl") or r"C:\Program Files\Git\usr\bin\openssl.exe"
    cert = HOME / f"lan-{ip}.crt"
    key = HOME / f"lan-{ip}.key"
    if (
        not (key.exists() and cert.exists())
        or subprocess.run(
            [openssl, "x509", "-in", str(cert), "-noout", "-checkend", "86400"],
            stdout=subprocess.DEVNULL,
            check=False,
        ).returncode
    ):
        subprocess.run(
            [
                openssl,
                "req",
                "-x509",
                "-newkey",
                "rsa:2048",
                "-nodes",
                "-days",
                "90",
                "-subj",
                "/CN=PPadeon QA",
                "-addext",
                f"subjectAltName=IP:{ip}",
                "-addext",
                "basicConstraints=critical,CA:FALSE",
                "-addext",
                "extendedKeyUsage=serverAuth",
                "-keyout",
                str(key),
                "-out",
                str(cert),
            ],
            check=True,
            stderr=subprocess.PIPE,
        )
    subprocess.run(
        [openssl, "x509", "-in", str(cert), "-noout", "-fingerprint", "-sha256"],
        check=True,
    )
    return {"ssl_keyfile": str(key), "ssl_certfile": str(cert)}


def lan(address):
    interface = ipaddress.ip_interface(address)
    if (
        not any(
            interface.network.subnet_of(ipaddress.ip_network(net))
            for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
        )
        or interface.network.prefixlen < 24
    ):
        raise ValueError("Specify one private IPv4 network, /24 or smaller")
    return str(interface.ip), str(interface.network)


async def run(address):
    from contextlib import nullcontext

    import uvicorn

    class Listener(uvicorn.Server):
        def capture_signals(self):
            return nullcontext()

    for name in list(os.environ):
        if (
            name.startswith(
                ("PPA_", "SUPABASE_", "OPENAI_", "GEMINI_", "GOOGLE_", "MODEL_API_")
            )
            or name in ("K_SERVICE", "SERPAPI_API_KEY")
        ):
            os.environ.pop(name)
    os.environ.update(qa_settings(ROOT / ".env"))
    os.environ.update(
        PPA_LOCAL_POSTGRES="1",
        PPA_DATA=str(MEDIA),
        PPA_LOCAL_DB_PASSWORD=(HOME / "api").read_text("ascii"),
        PPA_LOCAL_QA_FILE=str(
            HOME / "accounts.clixml" if (HOME / "accounts.clixml").exists()
            else ROOT.parent / "QA-members/accounts.clixml"
        ),
    )
    listeners = [("127.0.0.1", {})]
    if address:
        ip, network = lan(address)
        os.environ.update(PPA_LAN_HOSTS=ip, PPA_LOCAL_NETWORK=network)
        listeners.append((ip, certificate(ip)))
    web = ROOT / "web"
    if not (web / "build24/index.html").exists():
        raise SystemExit("Build web first")
    sys.path.insert(0, str(web))
    from server import app

    servers = [
        Listener(
            uvicorn.Config(
                app, host=ip, port=PORT, access_log=False, proxy_headers=False, **opts
            )
        )
        for ip, opts in listeners
    ]
    STOP.unlink(missing_ok=True)
    tasks = [asyncio.create_task(s.serve()) for s in servers]
    try:
        while not STOP.exists() and not any(t.done() for t in tasks):
            await asyncio.sleep(0.4)
    finally:
        for server in servers:
            server.should_exit = True
        await asyncio.gather(*tasks)
        STOP.unlink(missing_ok=True)


if __name__ == "__main__":
    import msvcrt

    if sys.argv[1:] == ["stop"]:
        if HOME.exists():
            STOP.touch()
        sys.exit()
    from database import create_home

    create_home()
    with (HOME / "server.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            raise SystemExit("QA is already running. Use run-qa.cmd stop first.")
        start_db()
        migrate()
        try:
            run_qa(sys.argv[1] if len(sys.argv) > 1 else None)
        except KeyboardInterrupt:
            pass
