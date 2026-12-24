"""Single Windows launcher. A second invocation requests a graceful shutdown."""

import msvcrt
import os
import socket
import sys
import threading
import time
import webbrowser
from contextlib import ExitStack
from pathlib import Path

import uvicorn

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "lan"
PORT = 8715
STOP = DATA / "server.stop"


def run():
    DATA.mkdir(parents=True, exist_ok=True)
    with (DATA / "server.lock").open("a+b") as lock, ExitStack() as stack:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            STOP.touch()
            for _ in range(100):
                time.sleep(0.1)
                try:
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                except OSError:
                    continue
                print("빠던 서버를 종료했습니다.")
                return
            raise SystemExit("종료 요청 후 대기 중입니다. 진행 중인 작업을 확인하세요.")
        STOP.unlink(missing_ok=True)
        if not (ROOT / "build24" / "index.html").is_file():
            raise SystemExit("web 폴더에서 npm run build를 먼저 실행하세요.")
        hosts = ["127.0.0.1"]
        ip = os.getenv("PPA_WIFI", "")
        if (
            ip.startswith("192.168.0.")
            and ip in socket.gethostbyname_ex(socket.gethostname())[2]
        ):
            hosts.append(ip)
        else:
            print("지정된 Wi-Fi 주소가 없어 이 PC에서만 실행합니다.")
        os.environ.update(
            PPA_DEMO="0", PPA_DATA=str(DATA), PPA_LAN_HOSTS=",".join(hosts)
        )
        sockets = []
        for host in hosts:
            sock = stack.enter_context(socket.socket())
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            sock.bind((host, PORT))
            sockets.append(sock)
            print(f"http://{host}:{PORT}/")
        server = uvicorn.Server(
            uvicorn.Config("server:app", access_log=False, proxy_headers=False)
        )

        def watch():
            while not server.started:
                time.sleep(0.1)
            if "--no-browser" not in sys.argv:
                webbrowser.open(f"http://127.0.0.1:{PORT}/")
            while not STOP.exists():
                time.sleep(0.25)
            server.should_exit = True

        threading.Thread(target=watch, daemon=True).start()
        print("종료하려면 실행 파일을 한 번 더 실행하거나 Ctrl+C를 누르세요.")
        try:
            server.run(sockets=sockets)
        except KeyboardInterrupt:
            pass
        finally:
            STOP.unlink(missing_ok=True)


if __name__ == "__main__":
    run()
