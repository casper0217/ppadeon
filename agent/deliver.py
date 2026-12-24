"""Submit local photos to the web platform's existing studio workflow."""

import argparse
import getpass
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

import httpx

MAX_BYTES = 12_000_000
MIME_TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}


class DeliveryError(Exception):
    pass


def loopback_url(value: str) -> str:
    try:
        url = urlsplit(value)
        port = url.port
    except ValueError:
        raise argparse.ArgumentTypeError(
            "로컬 서버 주소와 포트를 확인해 주세요."
        ) from None
    if (
        url.scheme not in {"http", "https"}
        or url.hostname not in {"127.0.0.1", "::1"}
        or url.username is not None
        or url.password is not None
        or port == 0
        or url.path not in {"", "/"}
        or url.query
        or url.fragment
    ):
        raise argparse.ArgumentTypeError(
            "이 PC의 루프백 주소를 입력하세요. 예: http://127.0.0.1:8715"
        )
    return url.geturl().rstrip("/")


def read_response(response: httpx.Response):
    try:
        data = response.json()
    except ValueError:
        data = None
    if response.status_code != 200:
        detail = data.get("detail") if isinstance(data, dict) else None
        message = (
            detail if isinstance(detail, str) else "서버가 요청을 처리하지 못했습니다."
        )
        raise DeliveryError(f"{message} (HTTP {response.status_code})")
    return data


def find_job(client: httpx.Client, job_id: int) -> dict:
    state = read_response(client.get("/api/state"))
    if not isinstance(state, dict):
        raise DeliveryError("스튜디오 작업 목록을 읽을 수 없습니다.")
    user = state.get("user") or {}
    if user.get("role") != "studio":
        raise DeliveryError("스튜디오 계정으로 로그인해 주세요.")
    job = next((job for job in state["jobs"] if job["id"] == job_id), None)
    if job is None:
        raise DeliveryError(
            "이 계정의 프로젝트 목록에서 지정한 번호를 찾을 수 없습니다."
        )
    return job


def pending_cuts(job: dict) -> dict[int, str]:
    if job["status"] not in {"본 촬영", "수정 요청"}:
        raise DeliveryError(f"현재 상태에서는 납품할 수 없습니다 ({job['status']}).")
    return {
        index: label
        for index, (label, versions) in enumerate(
            zip(job["cuts"], job["files"], strict=True), 1
        )
        if not versions or versions[-1]["result"] == "반려"
    }


def photo_type(path: Path) -> str:
    mime = MIME_TYPES.get(path.suffix.lower())
    if not mime or not path.is_file():
        raise DeliveryError(
            f"읽을 수 있는 JPG 또는 PNG 파일을 선택하세요 ({path.name})."
        )
    if path.stat().st_size > MAX_BYTES:
        raise DeliveryError(f"파일은 12MB 이하여야 합니다 ({path.name}).")
    return mime


def submit(client: httpx.Client, job: dict, paths: dict[int, Path]) -> int:
    required = pending_cuts(job)
    if not required or paths.keys() != required.keys():
        numbers = ", ".join(map(str, required))
        raise DeliveryError(
            f"이번에 제출할 컷 번호를 모두 지정하세요 ({numbers or '없음'})."
        )
    types = {index: photo_type(path) for index, path in paths.items()}

    photos = {}
    for index, path in paths.items():
        with path.open("rb") as file:
            content = file.read(MAX_BYTES + 1)
        if len(content) > MAX_BYTES:
            raise DeliveryError(f"파일은 12MB 이하여야 합니다 ({path.name}).")
        response = client.post(
            "/api/upload",
            params={"job": job["id"]},
            files={"file": (path.name, content, types[index])},
        )
        photo = read_response(response)
        if not isinstance(photo, str) or not re.fullmatch(
            r"/api/photo/[0-9a-f]{36}\.(jpg|png)", photo
        ):
            raise DeliveryError("업로드 결과에서 사진 경로를 읽을 수 없습니다.")
        photos[str(index - 1)] = photo

    try:
        result = read_response(
            client.post(
                "/api/job",
                json={
                    "id": job["id"],
                    "action": "deliver",
                    "version": len(job["events"]),
                    "photos": photos,
                },
            )
        )
    except httpx.RequestError:
        raise DeliveryError(
            "납품 응답을 받지 못했습니다. 재실행 전에 웹에서 프로젝트 상태를 확인하세요."
        ) from None
    if type(result) is not int or result != job["id"]:
        raise DeliveryError(
            "납품 응답을 확인할 수 없습니다. 재실행 전에 웹에서 프로젝트 상태를 확인하세요."
        )
    return result


def main() -> int:
    parser = argparse.ArgumentParser(
        description="로컬 사진을 빠던 웹 프로젝트에 납품합니다."
    )
    parser.add_argument("--api-url", type=loopback_url, default="http://127.0.0.1:8715")
    parser.add_argument(
        "--job-id", type=int, required=True, help="웹에서 확인한 프로젝트 번호"
    )
    parser.add_argument(
        "--demo-studio", type=int, choices=range(1, 9), help="시연용 스튜디오 번호"
    )
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument(
        "--list-cuts", action="store_true", help="납품할 컷의 번호와 이름 표시"
    )
    action.add_argument(
        "--cut",
        action="append",
        nargs=2,
        metavar=("번호", "경로"),
        help="파일별로 반복 지정",
    )
    args = parser.parse_args()
    if not 0 < args.job_id < 10**15:
        parser.error("프로젝트 번호를 확인해 주세요.")
    paths = {}
    for number, filename in args.cut or ():
        if not re.fullmatch(r"[1-9][0-9]?", number) or int(number) in paths:
            parser.error("중복 없이 양의 컷 번호를 지정하세요.")
        paths[int(number)] = Path(filename)

    try:
        with httpx.Client(
            base_url=args.api_url,
            headers={"x-ppadeon": "web"},
            trust_env=False,
            follow_redirects=False,
            timeout=25,
        ) as client:
            if args.demo_studio:
                login = {"mode": "demo", "id": args.demo_studio}
            else:
                if not sys.stdin.isatty():
                    raise DeliveryError(
                        "비밀번호를 입력할 수 있는 터미널에서 실행하세요."
                    )
                email = input("스튜디오 이메일: ").strip()
                password = getpass.getpass("비밀번호: ")
                login = {"mode": "login", "email": email, "password": password}
            read_response(client.post("/api/auth", json=login))
            job = find_job(client, args.job_id)
            if args.list_cuts:
                result = {"jobId": job["id"], "cuts": pending_cuts(job)}
            else:
                result = {
                    "jobId": submit(client, job, paths),
                    "submittedCuts": sorted(paths),
                }
    except DeliveryError as exc:
        print(exc, file=sys.stderr)
        return 1
    except httpx.RequestError:
        print(
            "로컬 서버와 통신할 수 없습니다. 서버 상태와 주소를 확인하세요.",
            file=sys.stderr,
        )
        return 1
    except (OSError, EOFError, KeyboardInterrupt):
        print("입력 또는 파일 읽기가 중단되었습니다.", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
