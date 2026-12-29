# 빠던 웹 v2.4

React / TypeScript / Vite와 FastAPI를 사용합니다. [팀 공동 테스트](../docs/local-qa.md)는 PostgreSQL과 로컬 사진 저장소를 사용합니다. 개인용 SQLite 시연은 별도 모드입니다. [클라우드 배포 가이드](../docs/deployment.md)는 향후 배포 시 참고합니다.

로그인 후 홈은 브랜드 /brand, 스튜디오 /studio, 관리자 /admin으로 구분됩니다. 관리자 메뉴의 /members에서 구독을 변경하고 /audit에서 기록을 확인합니다.

## 단일 포트 실행

서버 담당자는 [설치 절차](../docs/local-qa.md)를 마친 뒤 저장소 루트의 [run-ppadeon-lan.cmd](../run-ppadeon-lan.cmd)를 실행합니다. 이 PC는 http://127.0.0.1:8715/ 를 사용합니다. 팀원은 콘솔의 내부망 HTTPS 주소를 사용합니다. 종료할 때는 루트에서 `run-qa.cmd stop`을 실행합니다. 공용 Wi-Fi에서 실행하지 마세요.

공동 테스트 데이터는 저장소 루트의 `runtime/localqa/`에 저장합니다. 테스트 계정만 사용합니다. 기존 시연용 run-demo.cmd는 서버를 먼저 종료한 뒤에만 별도로 사용합니다. 화면을 수정하면 다시 빌드합니다.

- /business에서 기업 사이트와 도입문의를 제공합니다. 관리자 운영 현황에 최근 문의 100건이 표시됩니다.
- /login은 통합 로그인, /email은 이메일 로그인과 브랜드 가입, /company는 기업 정보와 역할별 계정 등록입니다. 등록번호는 형식만 확인합니다.

## 폴더 안내

| 경로 | 역할 |
|---|---|
| src/main.tsx · src/api.ts | 화면 이동, 로그인 상태, 공통 HTTP 요청 |
| src/features | 탐색, 로그인, 포트폴리오, 의뢰서, 대시보드, 프로젝트, 검수, 관리자 |
| src/components · src/styles · public | 재사용 UI, 스타일과 공개 예시 사진 |
| server.py · backend | 서버 진입점, DB와 세션, 인증, 회원·구독, 프로젝트, 파일, HTTP 정책 |
| tests · tests/browser | Python API 테스트와 Edge 사용자 여정 테스트 |
| data · build24 | Git 제외. 데이터와 새 빌드 산출물을 분리한다. 기존 dist는 구버전 서버용이다. |

[변경 내역과 보안 점검 결과](../docs/web-v2.3.md)

## 실행

빌드와 설치가 끝난 이 PC에서는 **run-demo.cmd**를 실행하고 [시연 홈](http://127.0.0.1:8715/)을 엽니다. 이미 실행 중이면 브라우저만 열면 됩니다. 구버전 포트 8711~8713과 데이터가 분리됩니다. 저장소에서 새로 설치하는 경우 Python 3.13, Node 24와 npm을 준비하고 저장소 루트에서 다음 명령을 실행합니다.

```powershell
Set-Location web
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
npm ci
npm run build
./run-demo.cmd
```

개발 중에는 시연 서버를 켜고 다른 터미널의 web 폴더에서 `npm run dev`를 실행합니다. Vite가 /api를 8715로 전달합니다. 시연 서버는 build24를 제공하므로 변경 후 다시 빌드합니다.

이 PC에서 npm이 PATH에 없으면 web 폴더에서 `node .tools/package/bin/npm-cli.js run build`로 빌드할 수 있습니다. .tools는 로컬 도구이며 소스에 포함하지 않습니다.

## 시연 순서

1. 회원가입/로그인에서 브랜드 체험을 선택합니다. 스튜디오 온도에 촬영을 의뢰합니다. 제품을 추가하고 정면·후면·디테일 등 유형과 장수를 지정합니다. 일정과 예산을 작성한 후 확인 단계에서 전송합니다.
2. 우측 상단 계정명에서 스튜디오로 전환합니다. 기본은 스튜디오 온도입니다. 다른 스튜디오에 의뢰했다면 작업 홈에서 해당 스튜디오를 선택합니다.
3. 견적서에 유효기한, 제품 도착, 샘플 제출, 회신 기한, 본 촬영, 납품일을 순서대로 입력합니다. 브랜드에서 변경 요청 또는 확정 후 제품 전달을 처리합니다.
4. 스튜디오에서 수령 후 샘플을 제출합니다. 브랜드가 승인한 뒤 스튜디오에서 본 촬영을 시작합니다. JPG/PNG는 각 12MB, 3,200만 화소 이하입니다.
5. 브랜드에서 정면은 승인하고 측면은 사유를 입력해 반려합니다. 스튜디오에서 측면만 재제출하고 브랜드가 승인합니다. 필요 시 제품 반환도 처리합니다.
6. 관리자 체험에서 구독 중지와 복구를 시험합니다. 웹 검수, 검색 노출, 신규 견적에 적용됩니다. 별도의 옷결 실행 파일은 제어하지 않습니다.

로그인한 브랜드의 북마크는 서버에, 방문자의 북마크는 현재 브라우저에 저장됩니다. 진행 알림은 종 아이콘으로 조회합니다.

## 스튜디오 입점 등록

기업 회원가입에서 스튜디오를 선택하거나 소셜 가입에서 스튜디오를 선택하면 입점 등록 화면으로 이동합니다. 등록을 마친 뒤에는 작업 관리 → 입점 정보 관리에서 수정합니다.

1. 브랜드에 공개할 활동명을 40자 이내로 입력합니다. 등록된 사업자명과 공백·대소문자만 다른 이름은 사용할 수 없습니다.
2. 촬영하는 의류를 1~3종 고르고 8개 전문 분야에서 하나 이상 선택합니다. 고른 의류마다 검색 카테고리에 노출됩니다. 활동 지역은 선택 사항입니다.
3. 소개글을 300자 이내로 작성합니다.
4. 분야마다 컷·건·시간 중 단위를 선택하고 1~999,999,999원 사이의 정수 금액을 입력합니다. 검색 목록에는 최저 단가가, 상세 화면과 의뢰서에는 분야별 단가가 표시됩니다. 실제 견적은 별도로 협의합니다.
5. 공개 권한이 있는 JPG·PNG 1~6장을 올리고 대표 사진과 사진별 의류 종류를 지정합니다. 홈의 분야별 촬영 예시에도 표시됩니다. 각 사진은 12MB와 3,200만 화소 이하여야 합니다. ‘저장하고 공개하기’를 누르면 활성 스튜디오가 검색에 노출됩니다.

내부망 서버는 PostgreSQL의 `ppadeon` 스키마를 사용합니다. 기업명은 `companies.name`, 활동명은 `users.name`에 저장합니다. `users.profile` JSONB에 소개글, 분야별 단가(`services`), 최저가와 사진 경로를 저장합니다. 사진 공개 권한은 `photos`에서 관리하고 이미지 파일은 `runtime/localqa/photos/`에 저장합니다.

## 운영 구분

- 시연 모드는 로컬 전용입니다. 관리자 체험을 포함해 시연 계정은 누구나 전환할 수 있습니다. 실제 고객 정보와 비공개 사진은 사용하지 마세요. 샘플 업체 40곳과 요금은 가상입니다(backend/demo_catalog.py). 의류 예시 사진의 출처와 가공 방법은 [이미지 출처](PHOTOS.md)를 참고하세요.
- 시연 DB와 파일은 web/data/demo-v24에 저장합니다. 별도 테스트는 PPA_DEMO를 설정하지 않고 `.venv/Scripts/python.exe -m uvicorn server:app --host 127.0.0.1 --port 8715 --no-access-log`로 실행합니다. 이 경우 data/private를 사용하며, 최초 실행 시 PPA_ADMIN_PASSWORD 환경 변수에 12자 이상의 암호를 지정하면 admin@ppadeon.local 계정을 생성합니다. 관리자는 /admin으로 로그인합니다.
- 실제 공개 서비스 전에는 메일 인증·비밀번호 재설정·탈퇴, 관리자 추가 인증, HTTPS, 저장 한도와 미사용 파일 정리, 백업, 견적 확정 후 일정 재협의·계약 취소 정책, 이미지 이용 권한을 검토해야 합니다. 실결제, 배송사 연결, 테더 감지·AI 분류 및 PC 라이선스 연동은 포함하지 않습니다.

## 검증

- `.venv/Scripts/python.exe -m pytest -q`로 계정과 권한, 견적 변경, 샘플 승인, 파일 접근, 재검수, 구독, 반환을 확인합니다.
- `node tests/browser/journey.mjs`는 Edge와 임시 서버를 사용해 의뢰부터 다운로드 링크 표시까지 확인합니다.
- `node tests/browser/check.mjs`는 실행 중인 시연 홈에서 PC·모바일 화면과 의뢰 양식을 확인합니다.

## 브랜드 업무 도우미

- 로그인한 브랜드 계정에서 업무 도우미를 열 수 있습니다. 대화 저장과 삭제는 로그인한 담당자의 사용자 ID를 기준으로 처리합니다. 로컬 시연에서 고객 대화 열람용 계정은 일반 관리자 권한과 구분됩니다.
- 모델을 사용하려면 서버에 `PPA_CHATBOT_PROVIDER=openai`, `OPENAI_API_KEY`와 필요에 따라 `PPA_OPENAI_MODEL`을 설정하세요. 기본 OpenAI 모델 설정명은 `gpt-6.2-sol`입니다.
- 로컬 시연에서 Supabase 테스트용 대화와 문의를 연결하려면 `requirements-cloud.txt`를 설치하고 `PPA_DEMO=1`, `PPA_SUPPORT_SUPABASE_TEST=1`, 테스트 DB의 `PPA_DATABASE_URL`을 설정합니다. 테스트 스키마에는 `ppadeon_chatbot_test.chat_turns`와 `ppadeon_chatbot_test.inquiries`가 필요합니다. 공유 테스트 DB에는 가상 데이터만 사용합니다.
- 클라우드 배포 전에 `supabase/migrations/20261225000100_chat_history.sql`을 배포 담당자와 검토하고 기존 마이그레이션 다음에 적용합니다. 팀의 외부 이미지 제한에 따라 기본 시연은 로컬 예시 이미지와 Pinterest 검색 링크를 사용합니다. 실제 외부 이미지 검색은 제공사 연동 및 표시 정책 확인이 필요합니다.

### 자연어 촬영 레퍼런스 검색

챗봇에 **따듯한 무드의 바지 래퍼런스 찾아줘**처럼 입력하면, `site:pinterest.com`을 앞에 붙여 Google 이미지에서 검색합니다. 서버의 비밀 환경변수 `SERPAPI_API_KEY`를 설정하면 Pinterest 핀 최대 6개를 챗봇 카드로 표시합니다. 키가 없거나 결과를 불러올 수 없으면 같은 검색어로 Google 이미지를 여는 버튼을 표시합니다. 분야 선택 버튼과 Pinterest 보드 연결은 별도로 동작합니다.

### Pinterest 보드 레퍼런스

브랜드 계정으로 챗봇을 열고 **촬영 레퍼런스 → 내 Pinterest 보드**에서 계정을 연결합니다. 연결 계정의 공개 보드를 선택하면 핀과 원본 링크를 볼 수 있습니다. 핀은 조회할 때만 불러오며 챗봇 기록이나 AI 모델에 전달하지 않습니다. 연결은 현재 빠던 로그인 세션에만 적용됩니다. 로그아웃하거나 연결이 만료되면 다시 연결합니다.

- Pinterest 개발자 앱을 등록하고, **Redirect URIs**에 빠던 웹 주소 뒤 `/brand`를 붙여 등록합니다. 예를 들어 `https://example.com/brand`를 사용합니다. 승인된 Pinterest 앱에서 읽기 권한 `boards:read`와 `pins:read`를 사용합니다.
- 서버 환경변수로 `PPA_PINTEREST_CLIENT_ID`, `PPA_PINTEREST_CLIENT_SECRET`, `PPA_PINTEREST_REDIRECT_URI`, `PPA_PINTEREST_TOKEN_KEY`를 설정합니다. 마지막 값은 `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`로 별도 생성한 키입니다. 여러 서버에서 같은 데이터베이스를 쓸 경우 같은 키를 서버 비밀 설정에 넣습니다.
- PostgreSQL 환경에서는 연결 설정을 켜기 전에 `supabase/migrations/20261229000100_pinterest_sessions.sql`을 적용합니다. 별도 데모 스키마를 선택한 경우 해당 앱 스키마와 역할에 같은 테이블 및 권한을 적용합니다. SQLite 환경에서는 앱 시작 시 생성합니다.

### 챗봇 임시 답변 복구

프로세스 종료 후 답변 복구를 활성화하려면 대화 DB와 독립된 PostgreSQL에 [임시 답변 스키마](../supabase/chatbot-recovery/001_answer_checkpoints.sql)를 적용합니다. 환경별로 별도 DB를 사용하고 모든 웹 서버에 같은 전용 로그인 DSN을 `PPA_CHAT_CHECKPOINT_DSN`으로 설정합니다. 인증서 검증이 가능한 호스트와 CA를 설정해야 합니다. 전용 로그인에는 스키마 사용 권한과 임시 답변 테이블의 조회·추가·수정·삭제 권한만 부여합니다.

활성화 전에 해당 DB에서 [만료 행 정리 SQL](../supabase/chatbot-recovery/cleanup_expired.sql)을 매분 실행하고 실패를 감시하도록 예약합니다. 답변은 생성 후 최대 15분 동안만 복구에 사용됩니다. 만료 행의 물리 삭제는 예약 작업에서 수행합니다. 백업이나 복제에도 같은 데이터 보관 정책을 적용합니다.

저장이 켜진 자유 질문 중 요청 ID가 있는 경우에만 답변 본문을 임시 저장합니다. 최종 저장 후에는 임시 행을 정리하고 저장된 대화나 삭제 표식을 우선합니다. 임시 저장소 조회에 실패하면 503으로 재시도를 요청합니다. 이 설정을 비워 두면 기존 서버 내 저장 재시도 동작을 사용합니다.
- 모의 AI로 챗봇 화면을 확인하려면 `web`에서 `node tests/browser/chatbot.mjs`를 실행합니다. 필요하면 `PYTHON` 환경 변수로 가상환경의 Python을 지정합니다.

## v2.4 기업 서비스 및 소셜 로그인

- /business는 브랜드와 스튜디오의 이용 절차를 구분합니다. 헤더의 기업 서비스 버튼으로 바로 이동합니다.
- Access.tsx는 통합 로그인과 기업 가입, Business.tsx는 기업 소개와 문의, SocialLogin.tsx는 제공사 선택과 가입 완료, backend/social.py는 인증 코드 교환과 세션 발급을 담당합니다.
- 서버 PC의 루프백 주소에서만 [설계 보고서 다운로드](http://127.0.0.1:8715/downloads/ppadeon-v2.4.html)를 제공합니다. backend/report.py가 요청마다 스키마와 파일 목록으로 생성하며 서버에 보고서를 저장하지 않습니다.

### 제공사 앱 설정

서버 프로세스에 PPA_PUBLIC_URL을 지정합니다. 기본값은 http://127.0.0.1:8715 입니다. 이 주소 뒤에 아래 경로를 붙인 전체 URL을 제공사에 등록하고 같은 주소로 접속합니다. 제공사가 로컬 주소를 허용하지 않으면 등록 가능한 HTTPS 테스트 도메인이 필요합니다. Vite 개발 포트와 시연 주소를 혼용하지 않습니다.

| 제공사 | 서버 환경 변수 | 콜백 경로 |
|---|---|---|
| [Google](https://developers.google.com/identity/protocols/oauth2/web-server) | PPA_GOOGLE_CLIENT_ID, PPA_GOOGLE_CLIENT_SECRET | /api/social/google/callback |
| [카카오](https://developers.kakao.com/docs/latest/ko/kakaologin/rest-api) | PPA_KAKAO_CLIENT_ID (REST API 키), PPA_KAKAO_CLIENT_SECRET (시크릿 사용 시 필수) | /api/social/kakao/callback |
| [네이버](https://developers.naver.com/docs/login/api/api.md) | PPA_NAVER_CLIENT_ID, PPA_NAVER_CLIENT_SECRET | /api/social/naver/callback |

키는 서버 환경에서만 관리하고 저장소와 클라이언트에 넣지 않습니다. 설정 후 서버를 재시작하고 /api/social/providers에서 설정 여부를 확인합니다. true는 키 입력 여부만 표시합니다. 실제 앱 동의, 취소, 신규 가입과 재로그인은 제공사별 검증이 필요합니다. 콜백 쿼리가 프록시 로그에 기록되지 않도록 설정합니다.

최초 인증 후 /signup에서 역할과 이름, 동의를 받습니다. 제공사별 고유 ID로 식별하며 기존 이메일 계정과 자동 병합하지 않습니다. 인증 요청은 10분 이내 한 번만 사용합니다. 관리자 가입은 지원하지 않습니다.
