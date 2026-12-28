"""Loopback only. Render metadata on demand, without reading customer rows."""

import json
import platform
import sqlite3
from contextlib import closing
from html import escape

from fastapi import APIRouter, Request, Response

from . import accounts, auth, cloud, media, projects, questions, social
from .core import ROOT, connect, require

router = APIRouter()
tables = {
    "companies": "기업 등록 정보 · uid → users.id",
    "inquiries": "도입문의 · 관리자만 열람",
    "users": "회원 · 역할 · 구독 상태 · 프로필 JSON",
    "social_accounts": "제공사와 고유 ID 조합 → users.id",
    "social_flows": "인증 요청 및 가입 대기 · 10분 만료",
    "sessions": "uid → users.id · 세션 해시와 만료",
    "auth_attempts": "로그인 시도 제한",
    "jobs": "brand·studio → users.id · 의뢰, 견적, 상태와 검수 내역은 doc JSON",
    "photos": "owner → users.id · job → jobs.id · 공개 여부",
    "bookmarks": "브랜드 uid와 관심 스튜디오 → users.id",
    "questions": "스튜디오 문의와 답변 · 비공개 여부",
    "logs": "운영 기록",
}


def table(head, rows):
    def row(tag, values):
        return (
            "<tr>"
            + "".join(f"<{tag}>{escape(str(v))}</{tag}>" for v in values)
            + "</tr>"
        )

    return (
        "<table><thead>"
        + row("th", head)
        + "</thead><tbody>"
        + "".join(row("td", r) for r in rows)
        + "</tbody></table>"
    )


def technology():
    """Show pinned versions, without exporting the contents of lock files."""
    packages = json.loads((ROOT / "package-lock.json").read_text(encoding="utf-8"))[
        "packages"
    ]
    versions = {
        name.removeprefix("node_modules/"): meta.get("version")
        for name, meta in packages.items()
    }
    for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines():
        name, sep, value = line.partition("==")
        if sep:
            versions[name] = value

    def pins(*names):
        return " · ".join(
            f"{name} {versions.get(name) or '버전 확인 필요'}" for name in names
        )

    return [
        (
            "웹 화면",
            pins("react", "react-dom", "typescript"),
            "브랜드·스튜디오·관리자 화면과 회원가입",
        ),
        (
            "빌드 및 UI",
            pins("vite", "lucide-react", "pretendard"),
            "정적 파일 빌드, 아이콘과 글꼴",
        ),
        (
            "웹 서버",
            f"Python {platform.python_version()} · "
            + pins("fastapi", "uvicorn", "pydantic"),
            "HTTP 요청 처리, 입력 검증과 권한 확인",
        ),
        (
            "데이터",
            "PostgreSQL · 로컬 DB" if cloud.LOCAL_POSTGRES else f"SQLite {sqlite3.sqlite_version} · 로컬 파일",
            "회원·프로젝트 및 사진 메타데이터 저장",
        ),
        ("인증", pins("argon2-cffi", "httpx"), "비밀번호 해시, 소셜 로그인 코드 교환"),
        (
            "사진",
            pins("pillow", "python-multipart"),
            "JPG·PNG 업로드와 공개 포트폴리오 이미지 처리",
        ),
        (
            "테스트",
            pins("pytest", "playwright-core", "ruff"),
            "API·브라우저 테스트 및 코드 검사",
        ),
    ]


ARCHITECTURE = """<section id="architecture"><h2>01　시스템 아키텍처</h2>
<div class="diagram">
<div class="nodes"><div>브랜드 웹<br><small>의뢰 · 승인 · 검수</small></div><div>스튜디오 웹<br><small>견적 · 촬영 · 납품</small></div><div>관리자 웹<br><small>회원 · 문의 · 기록</small></div></div>
<p>↕　같은 주소에서 화면과 API 제공　·　HTTP 8715</p>
<div class="server">Uvicorn → FastAPI　/　server.py<br><small>React 정적 파일 · 요청 정책 · 인증 및 세션 · 프로젝트 상태 · 사진 접근 권한</small></div>
<p>↕　데이터 조회 및 저장</p>
<div class="nodes"><div>SQLite<br><small>web.sqlite · 업무 데이터</small></div><div>로컬 사진 파일<br><small>photos.id로 파일 연결</small></div></div></div>
<p>작업 폴더의 run-ppadeon-lan.cmd가 web/serve.py를 실행합니다. 이 PC와 같은 Wi-Fi 대역의 사용자는 한 서버와 web/data/lan 폴더를 공유합니다. 보고서 다운로드는 이 PC의 루프백 주소로 제한됩니다.</p>
<p><b>스튜디오 PC 연동 계획</b>　현재 웹에는 스튜디오가 작업한 JPG·PNG를 직접 제출합니다. 별도 촬영 도구의 C#·WinForms, Python·OpenCV, ONNX Runtime·DirectML은 웹 서버의 필수 의존성에 포함되지 않습니다. 자동 전송 및 AI 분류 연동은 보류 상태입니다.</p></section>"""


@router.get("/downloads/ppadeon-v2.4.html")
def download(request: Request):
    require(
        request.client
        and request.client.host in ("127.0.0.1", "::1")
        and request.url.hostname in ("127.0.0.1", "localhost", "::1"),
        code=404,
    )
    schema = []
    with (cloud.transaction(read_only=True) if cloud.LOCAL_POSTGRES else closing(connect())) as db:
        for name, notes in tables.items():
            if cloud.LOCAL_POSTGRES:
                cols = db.execute("""
                    SELECT a.attname AS name, format_type(a.atttypid,a.atttypmod) AS type,
                    EXISTS (SELECT 1 FROM pg_index i WHERE i.indrelid=a.attrelid
                        AND i.indisprimary AND a.attnum=ANY(i.indkey)) AS pk
                    FROM pg_attribute a WHERE a.attrelid=to_regclass(?)
                    AND a.attnum>0 AND NOT a.attisdropped ORDER BY a.attnum
                """, ("ppadeon." + name,)).fetchall()
            else:
                cols = db.execute(f"PRAGMA table_info({name})").fetchall()
            schema.append(
                (
                    name,
                    notes,
                    " · ".join(
                        f"{c['name']} {c['type']}" + (" [PK]" if c["pk"] else "")
                        for c in cols
                    ),
                )
            )
    folders = [
        ("docs/", "기획서와 개발 기록", "버전별 문서"),
        ("otgyeol/", "독립 실행 촬영·편집 도구", "웹 연동 보류"),
        (
            "web/",
            "React + FastAPI 실행",
            "serve.py · server.py · run-demo.cmd · vite.config.ts · package.json · requirements.txt",
        ),
    ]
    for folder, desc in [
        ("src", "화면 이동과 API"),
        ("src/features", "서비스별 화면"),
        ("src/components", "공통 입력 UI"),
        ("src/styles", "스타일"),
        ("backend", "서버 기능"),
        ("tests", "API 검증"),
        ("tests/browser", "브라우저 검증"),
    ]:
        folders.append(
            (
                "web/" + folder + "/",
                desc,
                " · ".join(
                    sorted(
                        f.name
                        for f in (ROOT / folder).iterdir()
                        if f.suffix in (".py", ".tsx", ".ts", ".mjs", ".css")
                    )
                ),
            )
        )
    folders.extend(
        [
            ("web/public/", "공개 리소스", "예시 이미지"),
            (
                "web/data/",
                "로컬 데이터",
                "lan 내부망 · demo-v24 시연용 · private 일반용",
            ),
            ("web/build24/", "정적 빌드", "구버전 build 및 dist와 분리"),
        ]
    )
    features = [
        (
            "공개",
            "/explore · /business",
            "분야별 촬영 예시와 공개 스튜디오 탐색 · 기업 가입 및 도입문의",
        ),
        (
            "회원",
            "/login · /email · /company · /signup",
            "이메일 또는 소셜 인증 → 최초 가입 시 유형·이름·동의 확인 → 역할별 홈",
        ),
        (
            "브랜드",
            "/brand · /saved",
            "관심 스튜디오 저장 → 제품·희망 일정·예산 입력 → 견적 확인 → 샘플 승인 → 본 촬영 검수·수정 요청 → 납품 확인",
        ),
        (
            "스튜디오",
            "/studio · /profile",
            "포트폴리오 등록 → 의뢰 검토와 일정·견적 제안 → 샘플 제출 → 승인 후 본 촬영 → 결과물 제출·재작업",
        ),
        (
            "관리자",
            "/admin · /members · /audit",
            "별도 로그인 → 도입문의 확인 · 회원 구독 중지·복구 · 운영 기록 확인",
        ),
    ]
    routes = [
        (m.__name__.split(".")[-1], ", ".join(sorted(r.methods)), r.path)
        for m in (auth, accounts, projects, media, social)
        for r in m.router.routes
    ]
    html = """<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>빠던 | 웹 설계 및 운영 현황</title><style>
body{margin:4% auto;padding:0 4%;max-width:1050px;font:15px/1.7 'Malgun Gothic',sans-serif;color:#162843}
header{background:#142945;color:white;padding:28px;border-radius:18px}h1{margin:5px 0}h2{margin:36px 0 10px;color:#164fa9}a{display:inline-block;color:#aadaff;margin-right:22px}
table{border-collapse:collapse;width:100%;font-size:14px}td,th{padding:11px;text-align:left;border-bottom:1px solid #dce4ee;overflow-wrap:anywhere}th{background:#eaf3ff}td:first-child{font-weight:bold;width:20%}td:nth-child(2){width:30%}tr{break-inside:avoid}tr:nth-child(even){background:#f8faff}p{color:#51637b}h2{break-after:avoid}@media print{header,a{color:black}body{margin:0}td,th{font-size:11px;padding:5px}}
section,.diagram{break-inside:avoid}.diagram{padding:20px;border:1px solid #dce4ee;border-radius:16px;text-align:center;background:#f6f9fe}.nodes{display:flex;gap:12px;flex-wrap:wrap}.nodes div,.server{flex:1 1 148px;padding:14px;border-radius:10px;font-weight:bold;background:white;border:1px solid #caddf7}.server{background:#174e9a;color:white}.diagram small{font-weight:normal}.diagram p{margin:9px 0;font-size:13px}h1{line-height:1.35}h2{line-height:1.45}header a{font-size:14px;margin-top:12px}table{table-layout:fixed}@media(max-width:600px){body{font-size:14px}h1{font-size:22px}th,td{font-size:12px;padding:6px}td:first-child,th:first-child{width:24%}}@media print{.server{color:black;background:white}header{padding:0}header a{display:none}#db,#api{break-before:page}th:first-child{width:20%}th:nth-child(2){width:30%}}</style><header>PPaDeon　/　WEB 2.4<h1>제품 촬영 플랫폼 설계 및 운영 현황</h1>
<a href="#architecture">01 아키텍처</a><a href="#stack">02 기술 스택</a><a href="#flow">03 기능</a><a href="#db">04 DB 구조</a><a href="#files">05 폴더</a><a href="#api">06 API</a><a href="#ops">07 운영</a></header>"""
    html += ARCHITECTURE
    html += (
        '<h2 id="stack">02　기술 스택</h2><p>Python과 SQLite는 서버 실행 버전입니다. 패키지는 package-lock.json과 requirements.txt의 고정 버전을 표시합니다.</p>'
        + table(["영역", "기술 및 버전", "역할"], technology())
    )
    html += """<h2 id="flow">03　역할별 업무 흐름</h2>"""
    html += table(["대상", "경로", "주요 기능"], features)
    html += (
        '<h2 id="db">04　SQLite 데이터 구조</h2><p>PK는 기본 키, 화살표는 논리적 참조를 의미합니다. 실제 회원 데이터와 인증 값은 포함하지 않습니다.</p>'
        + table(["테이블", "용도와 관계", "컬럼 및 형식"], schema)
    )
    html += "<p><b>주요 관계</b>　한 회원은 여러 촬영 프로젝트에 참여할 수 있습니다. jobs.brand와 jobs.studio는 각각 의뢰인과 촬영 업체의 users.id입니다. 사진은 photos.job으로 프로젝트에 연결되며, 0이면 스튜디오 포트폴리오용입니다. 이미지 본문은 파일로 저장됩니다.</p>"
    html += '<h2 id="files">05　저장소 구성</h2>' + table(
        ["경로", "담당 영역", "파일 및 구분"], folders
    )
    html += '<h2 id="api">06　서버 인터페이스</h2>' + table(
        ["모듈", "메서드", "경로"], routes
    )
    html += '<h2 id="ops">07　로그인 및 운영 점검</h2>' + table(
        ["제공사", "서버 설정", "콜백 경로"],
        [
            (
                p,
                "키 설정됨 · 실인증 별도 확인" if social.enabled(p) else "앱 키 필요",
                f"/api/social/{p}/callback",
            )
            for p in social.PROVIDERS
        ],
    )
    html += "<p>서비스 기준 주소와 콜백 경로를 합쳐 제공사에 등록합니다. 이메일이 같아도 자동 병합하지 않습니다. 공개 전 HTTPS, 시연 모드 해제, 제공사별 실제 계정 로그인, DB 및 이미지 복원 테스트가 필요합니다.</p><p>내부망에서는 테스트 데이터를 사용합니다. 백업할 때는 서버 종료 후 web/data/lan의 DB와 이미지 파일을 함께 보관합니다. 시연용 data/demo-v24는 별도로 관리합니다.</p></html>"
    if cloud.LOCAL_POSTGRES:
        html = (html.replace("SQLite", "PostgreSQL").replace("web.sqlite", "ppadeon_local")
                .replace("web/serve.py", "localqa/serve.py").replace("web/data/lan", "runtime/localqa")
                .replace("HTTP 8715", "로컬 HTTP · 내부망 HTTPS 8715"))
    return Response(
        html,
        media_type="text/html",
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": 'attachment; filename="ppadeon-v2.4.html"',
        },
    )
