"""빠던 체험관 배포 예제. 기본 실행은 로컬 JSON과 사진만 검사한다.

VS Code에서 web/.venv의 Python을 선택한다. 아래 세 함수가 진입점이다.
inspect_example()   추가 업체를 메모리에서만 시험
publish()           검토를 마친 preview.json 데이터만 갱신
publish(full=True)  웹과 API를 배포하고 데이터를 갱신
"""
import json
import os
import re
import subprocess
import sys

import httpx
from preview_studios import ROOT, catalog, seed
from setup_supabase import parse_connection, psycopg, setting, setup_values

WEB = ROOT / "web"
DATA = ROOT / "data/studios"
NODE = WEB / ".tools/node/node.exe"
NPM = NODE.parent / "node_modules/npm/bin/npm-cli.js"
GCLOUD = WEB / ".tools/google-cloud-sdk/bin/gcloud.cmd"
FIREBASE = WEB / "data/firebase-tools/node_modules/firebase-tools/lib/bin/firebase.js"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def prepare(extra=None):
    """기존 40곳과 추가 목록을 합친다. extra는 저장하지 않는 연습용 업체다."""
    additions = read_json(DATA / "preview.json")
    if extra is not None:
        additions.append(extra)
    for item in additions:
        if item.get("isFictional") is not True or type(item["id"]) is not int or item["id"] >= -1000:
            raise ValueError("가상 업체에는 -1001 이하의 고유 정수 ID가 필요합니다.")
        if not (1 <= len(item["categories"]) == len(item["samples"]) == len(item["shots"]) <= 3):
            raise ValueError("분야별로 사진과 촬영 유형을 하나씩 지정하세요.")
        if not all(re.fullmatch(r"[a-z0-9_-]+", s) for s in item["samples"]):
            raise ValueError("사진은 확장자를 제외한 파일명으로 입력하세요.")
        if not item["rates"] or not all(type(v) is int and v > 0 for v in item["rates"].values()):
            raise ValueError("단가는 양의 정수여야 합니다.")
        if not 1 <= item["minimum"] <= 500 or not 1 <= item["days"] <= 365:
            raise ValueError("최소 수량과 납기를 확인하세요.")
    rows = catalog(additions)
    if len(rows) > 100:
        raise ValueError("100곳 초과 시 먼저 /api/state에 페이지 처리를 추가하세요.")
    return rows


def inspect_example():
    sample = read_json(DATA / "next-studio.example.json")
    current = prepare()
    if any(row["id"] == sample["id"] for row in current):
        print(f"현재 {len(current)}곳. 예시 ID가 이미 사용 중입니다.")
        return
    proposed = prepare(sample)
    print(f"현재 {len(current)}곳 → 예시 포함 {len(proposed)}곳. 파일과 DB 변경 없음.")


def save_to_supabase(rows, ref):
    """기존 프로젝트의 가상 업체 전용 테이블만 갱신한다."""
    uri, password, *_ = setup_values((ROOT / ".env").read_text("utf-8-sig"))
    host, password = parse_connection(uri, ref, password)
    try:
        with psycopg.connect(
            host=host, port=5432, dbname="postgres", user="postgres." + ref,
            password=password, connect_timeout=12, prepare_threshold=None,
            sslmode="verify-full", sslrootcert=str(WEB / "backend/prod-ca-2021.crt"),
        ) as db:
            if not db.execute("SELECT to_regclass('ppadeon_preview.studios')").fetchone()[0]:
                raise ValueError("기존 체험관 DB인지 확인하세요.")
            # 같은 code는 수정하고, 새 code는 추가한다. 오류가 발생하면 자동 롤백한다.
            seed(db, rows)
            hidden = {r[0] for r in db.execute(
                "SELECT code FROM ppadeon.preview_visibility WHERE visible=0"
            )}
            return [row for row in rows if row["code"] not in hidden]
    except psycopg.Error as exc:
        raise RuntimeError(f"체험관 저장 실패 ({exc.sqlstate})") from None


def run(*args, cwd=ROOT):
    """각 도구가 실패하면 다음 단계로 넘어가지 않는다."""
    env = os.environ.copy()
    env["PATH"] = str(NODE.parent) + os.pathsep + env.get("PATH", "")
    subprocess.run([str(a) for a in args], cwd=cwd, env=env, check=True)


def deploy_web(project, ref, origin):
    """이미 운영 중인 빠던 서비스 전용. 기존 Secret Manager 연결을 유지한다."""
    hosting = read_json(ROOT / "firebase.json")["hosting"]
    route = hosting["rewrites"][0]
    if hosting["public"] != "web/build24" or route["source"] != "/api/**":
        raise ValueError("Firebase 배포 경로를 확인하세요.")
    service = route["run"]["serviceId"]
    region = route["run"]["region"]
    if (service, region) != ("ppadeon-api", "asia-northeast3"):
        raise ValueError("기존 Cloud Run 대상과 다릅니다.")

    # 1. 고정된 패키지 버전으로 웹을 빌드하고 API 테스트를 통과해야 한다.
    run(NODE, NPM, "ci", cwd=WEB)
    run(NODE, NPM, "run", "build", cwd=WEB)
    run(sys.executable, "-m", "pytest", "-q", cwd=WEB)

    # 2. Cloud Run에 기존 서비스가 있는지 확인한 후 새 API를 배포한다.
    target = [service, "--project=" + project, "--region=" + region]
    run(GCLOUD, "run", "services", "describe", *target, "--format=value(status.latestReadyRevisionName)")
    settings = f"PPA_CLOUD=1,PPA_DEMO=0,PPA_PREVIEW_CATALOG=1,PPA_PUBLIC_URL={origin},SUPABASE_URL=https://{ref}.supabase.co"
    run(GCLOUD, "run", "deploy", *target, "--source=web", "--quiet", "--update-env-vars=" + settings)

    # 3. 사진을 포함한 빌드 결과물을 먼저 올리고, 이후 새 업체 데이터를 노출한다.
    run(NODE, FIREBASE, "deploy", "--only", "hosting", "--project", project, "--non-interactive")
    health = httpx.get(origin + "/api/health", timeout=45).raise_for_status().json()
    if not health.get("ok") or not health.get("cloud"):
        raise RuntimeError("API 점검 실패. 새 데이터 반영을 중단합니다.")


def publish(*, full=False):
    """저장된 목록만 반영한다. 연습용 JSON은 자동 포함되지 않는다."""
    rows = prepare()
    project = setting("FIREBASE_PROJECT_ID", r"[a-z][a-z0-9-]{4,28}[a-z0-9]")
    ref = setting("SUPABASE_PROJECT_REF", r"[a-z0-9]{20}")
    if project != "seasac-86bb2":
        raise ValueError("배포 프로젝트를 확인하세요.")
    origin = f"https://{project}.web.app"
    if full:
        deploy_web(project, ref, origin)
    rows = save_to_supabase(rows, ref)
    state = httpx.get(origin + "/api/state", timeout=45).raise_for_status().json()
    if state.get("demo") is not False or state.get("examples") != rows:
        raise RuntimeError("DB 반영 후 공개 API 결과가 다릅니다. 재실행 전 확인하세요.")
    print(f"체험관 {len(rows)}곳 확인 완료 · {origin}/explore")


if __name__ == "__main__":
    inspect_example()
