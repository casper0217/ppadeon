# 빠던 클라우드 배포 가이드

[프로젝트 소개](../README.md) · [데이터 이전 및 복구](postgresql.md) · [내부망 실행](../web/README.md)

**대상**　비어 있는 테스트 프로젝트에 처음 배포하는 팀을 위한 절차입니다. 코드를 GitHub에 올려도 자동 배포되지 않습니다. 설치된 클라우드 리소스가 없으면 로컬 모드로 개발할 수 있습니다.

| 구성 | 역할 |
| --- | --- |
| [Firebase Hosting](../firebase.json) | React 빌드인 `web/build24`를 제공합니다. `/api/**`를 먼저 Cloud Run으로 전달하고 나머지 화면 경로는 React에서 처리합니다. |
| [Cloud Run](../web/Dockerfile) | 서울 리전 `asia-northeast3`에서 `ppadeon-api`를 실행합니다. 로그인, 회원 권한, 견적, 검수, 사진 접근과 ZIP 생성을 담당합니다. |
| [Supabase PostgreSQL](../supabase/migrations/20261224000100_ppadeon.sql) | 전용 `ppadeon` 스키마에 업무 데이터와 챗봇 기록을 저장합니다. |
| [Supabase Storage](../web/backend/storage.py) | 포트폴리오와 납품용 이미지를 비공개 버킷에 저장합니다. 웹 API가 공개 범위와 프로젝트 권한을 확인합니다. |

이메일·Google·카카오·네이버 로그인과 역할별 권한은 기존 FastAPI에서 관리합니다. Firebase Auth와 Supabase Auth는 설정하지 않습니다. 옷결과 로컬 납품 도구는 현재 촬영 PC에서만 사용합니다.

## 배포 대상 설정

저장소 루트에서 [환경 파일 예시](../.env.example)를 같은 폴더의 `.env`로 복사합니다. 기존 파일은 덮어쓰지 않습니다. Firebase 프로젝트 설정의 프로젝트 ID와 Supabase 프로젝트 URL에서 첫 번째 점 앞의 참조 ID를 입력합니다. 프로젝트 이름이나 숫자형 프로젝트 번호는 사용할 수 없습니다.

```dotenv
FIREBASE_PROJECT_ID=your-firebase-project
SUPABASE_PROJECT_REF=abcdefghijklmnopqrst
```

자체 도메인을 연결했을 때만 `PPA_PUBLIC_URL`을 추가합니다. 명령줄 옵션이 파일보다 우선합니다. 이 파일은 배포 스크립트 전용이며 FastAPI와 프런트엔드에서 직접 읽지 않습니다. 1~3단계를 완료한 뒤 `.\deploy\firebase.ps1 -CheckCloud`로 점검하고 공개할 때만 `.\deploy\firebase.ps1 -Deploy`를 실행합니다. 비밀번호, DB URL, API 키는 이 파일에 넣지 않습니다.

## 1. 배포 전 준비

- Python 3.13, Node.js 24와 npm, PowerShell 7을 사용합니다. [웹 설치 절차](../web/README.md#실행)에 따라 가상환경을 준비합니다. 로컬 서버를 실행할 필요는 없습니다.
- 실제 배포에는 Firebase CLI와 Google Cloud CLI가 필요합니다. `firebase login`과 `gcloud auth login`을 실행하고 두 도구 모두 같은 Firebase 프로젝트에 접근 가능한지 확인합니다.
- Firebase 프로젝트에 웹 호스팅 기본 사이트를 준비합니다. [Cloud Run 연동](https://firebase.google.com/docs/hosting/cloud-run)에는 결제 계정 연결과 Blaze 요금제가 필요합니다. Cloud Run, Cloud Build, Artifact Registry, Secret Manager API를 사용 설정합니다. 배포 계정과 빌드 계정의 [소스 배포 권한](https://cloud.google.com/run/docs/deploying-source-code)을 확인합니다.
- 테스트와 운영 프로젝트를 분리합니다. Cloud Run 실행 시간, 빌드와 이미지 보관, 비밀키 사용, Supabase 저장량, 사진·ZIP 다운로드 전송량에 예산 알림을 설정합니다. 예산 알림이 지출을 강제로 막지는 않습니다.

## 2. Supabase 초기 설정

**Windows에서 처음 연결하는 경우**　Google Cloud 로그인과 3단계의 Secret Manager 항목 3개를 먼저 준비합니다. 빈 Supabase 프로젝트에서 다음 도구를 실행하면 아래 수동 SQL 적용, 전용 계정 생성, 버킷 생성, 비밀 버전 등록을 한 번에 처리합니다. 기존 스키마나 전용 역할이 있으면 중단합니다. 이미 운영 중인 환경에는 실행하지 않습니다.

```powershell
.\web\.venv\Scripts\python.exe -m pip install -r web/requirements-cloud.txt
.\web\.venv\Scripts\python.exe deploy/setup_supabase.py
```

Connect → Session pooler URI 전체와 DB 암호, 서버용 Secret key, 초기 빠던 관리자 암호를 로컬 창에 입력합니다. DB 관리자 암호는 접속에만 쓰고, 웹 실행용 DB 암호는 별도 생성합니다. 작업 도중 실패하면 적용된 버킷과 비밀 버전이 남을 수 있습니다. 재시도 전에 DB와 비밀 버전 상태를 확인합니다.

**수동으로 설정하는 경우**

1. 가급적 API와 가까운 리전에 빈 프로젝트를 만듭니다. SQL Editor에서 [초기 마이그레이션](../supabase/migrations/20261224000100_ppadeon.sql)을 한 번 적용합니다. 같은 이름의 역할이나 스키마가 있으면 소유자와 사용처부터 확인합니다. 기존 SQLite의 사용자와 사진은 복사되지 않습니다.
   초기 스키마 다음에 [챗봇 대화 내역](../supabase/migrations/20261225000100_chat_history.sql), [사진 파일 해시](../supabase/migrations/20261226000100_photo_content_digest.sql), [고객센터 문의 중복 방지](../supabase/migrations/20261226000200_support_request_receipts.sql)를 순서대로 적용합니다.
   PostgreSQL 연결 모드에서 필요한 테이블·컬럼이나 조회 권한이 빠졌으면 백엔드 시작이 실패합니다. 시작 로그에 표시된 SQL 파일과 시연·운영 대상 스키마의 적용 내역을 확인하세요.
2. 프로젝트의 관리자 계정으로 `psql`에 접속해 `\password ppadeon_api`로 별도 암호를 설정합니다. SQL 파일과 Git에는 암호를 기록하지 않습니다. `ppadeon`을 [Data API의 공개 스키마](https://supabase.com/docs/guides/api/using-custom-schemas)에 추가하지 않습니다.
3. 프로젝트의 Connect 화면에서 [Shared Pooler의 Transaction 모드](https://supabase.com/docs/guides/database/connecting-to-postgres)를 선택합니다. 사용자 이름을 `ppadeon_api.<프로젝트 참조 ID>`로 바꾸고 전용 암호는 URL 인코딩합니다. DNS 이름이 포함된 실제 풀러 주소를 사용합니다. 드라이버가 TLS 인증서를 검증합니다.
4. Storage에서 **비공개** 버킷 `ppadeon-photos`를 만듭니다. JPG·PNG, 파일당 12,000,000바이트를 허용합니다. 공개 읽기 정책은 만들지 않습니다. 시작할 때 버킷이 공개 상태이면 서버가 기동을 거부합니다.
5. API Keys에서 서버용 [Secret key](https://supabase.com/docs/guides/api/api-keys)를 발급합니다. 이 키는 RLS를 우회할 수 있으므로 브라우저, `VITE_*`, 채팅, 로그에 넣지 않습니다.

## 3. Cloud Run 권한과 비밀 설정

Google Cloud에서 실행 전용 서비스 계정 `ppadeon-run@<프로젝트 ID>.iam.gserviceaccount.com`을 생성합니다. 배포 담당자에게 이 계정을 사용할 권한을 부여합니다. 아래 세 값을 **Google Secret Manager**에 각각 등록하고 해당 비밀에만 실행 계정의 Secret Manager Secret Accessor 권한을 부여합니다. 값 끝에 줄바꿈을 넣지 않습니다.

| Secret Manager 이름 | 서버 환경 변수 | 등록할 값 |
| --- | --- | --- |
| `ppadeon-db-url` | `PPA_DATABASE_URL` | `postgresql://ppadeon_api.<ref>:<encoded-password>@<pooler-host>:6543/postgres` |
| `ppadeon-storage-key` | `SUPABASE_SECRET_KEY` | `sb_secret_`로 시작하는 프로젝트 서버 키 |
| `ppadeon-admin-password` | `PPA_ADMIN_PASSWORD` | 초기 관리자용 12자 이상의 고유한 무작위 암호 |

[배포 스크립트](../deploy/firebase.ps1)는 배포 시 최신 비밀의 버전 번호를 조회해 Cloud Run에 연결합니다. 관리자 계정 `admin@ppadeon.local`은 최초 기동 시 한 번 생성합니다. 이후 비밀 버전만 바꿔도 기존 관리자 암호는 바뀌지 않습니다. 관리자 로그인 후 비밀번호 변경 기능으로 교체합니다.

`PPA_CLOUD=1`, `PPA_DEMO=0`, `PPA_PUBLIC_URL`, `SUPABASE_URL`은 배포 스크립트에서 설정합니다. 기존 소셜 로그인은 [제공사별 키와 콜백 경로](../web/README.md#제공사-앱-설정)를 참고해 Cloud Run에 추가로 연결합니다. 키가 없는 제공사는 로그인할 수 없습니다.

## 4. 검증과 배포

저장소 루트에서 아래 명령을 실행합니다. 기본 모드는 프런트엔드 빌드와 SQLite 기반 테스트만 수행합니다.

```powershell
.\deploy\firebase.ps1
```

별도로 Hosting의 화면 경로를 확인하려면 다음 명령을 사용합니다. 실제 Cloud Run 연동은 배포 이후에 확인합니다.

```powershell
firebase emulators:exec --only hosting --project demo-ppadeon "node web/tests/browser/hosting.cjs"
```

실제 배포 전에는 다음 명령으로 Firebase 사이트 목록과 Google Cloud 결제 연결 여부, 실행 계정, 비밀 버전 메타데이터를 확인합니다. 배포 담당자에게 해당 설정의 조회 권한이 필요합니다. 이 명령은 리소스를 생성하지 않습니다. Supabase 접속과 버킷 상태는 API 서버 기동 시 확인합니다.

```powershell
.\deploy\firebase.ps1 -ProjectId "your-firebase-project" -SupabaseRef "abcdefghijklmnopqrst" -CheckCloud
```

초기에는 Supabase Free의 [파일 저장 한도](https://supabase.com/pricing) 1GB를 기준으로 운영합니다. 사용량 화면에서 저장량과 전송량을 별도로 확인합니다. 저장량이 800MB에 도달하면 수정본과 미사용 사진의 보관 기준을 검토하고 증설 여부를 결정합니다. 자동 삭제는 적용하지 않습니다.

**아래 명령은 외부 공개 및 비용 발생이 가능한 실제 배포 명령입니다.** 예시 두 값을 교체합니다. 먼저 테스트 프로젝트를 사용합니다. Firebase **프로젝트 ID**와 Supabase **프로젝트 참조 ID**를 입력합니다. 비밀키는 인자로 받지 않습니다.

```powershell
.\deploy\firebase.ps1 -ProjectId "your-firebase-project" -SupabaseRef "abcdefghijklmnopqrst" -Deploy
```

- 검증 후 Cloud Run 소스 배포 → Firebase Hosting 배포 → `/api/health`와 비로그인 `/api/state` 확인 순서로 실행합니다. 빌드는 [업로드 허용 목록](../web/.gcloudignore)을 적용해 로컬 DB·사진·가상환경을 전송 대상에서 제외합니다.
- 기본 주소는 `https://<프로젝트 ID>.web.app`입니다. 이미 연결된 자체 도메인이 있으면 `-Origin "https://서비스도메인"`을 지정합니다. 로그인과 POST 요청은 지정한 한 주소에서 확인합니다. Cloud Run 자체는 Hosting에서 호출할 수 있도록 공개되며 API 내부에서 권한을 검사합니다.
- Firebase Hosting이 전달하는 쿠키는 [`__session` 하나](https://firebase.google.com/docs/hosting/manage-cache#using_cookies)입니다. 소셜 인증 도중에는 임시 쿠키로 사용하고 인증 완료 후 로그인 세션으로 교체합니다. API 응답은 캐시하지 않습니다.
- [Hosting 요청 제한](https://firebase.google.com/docs/hosting/cloud-run)은 60초입니다. 사진 수가 많은 ZIP은 최대 용량으로 실측하고, 제한을 넘으면 비동기 묶음 생성과 만료 링크 방식으로 전환합니다. 현재 서버는 요청 중에 ZIP을 생성합니다.

## 5. 실제 서비스 연결 확인

- [ ] 비로그인 시 시연 계정이 없고 `/api/health`에서 `cloud`가 참입니다. 미로그인 상태에서 승인 사진을 내려받을 수 없습니다.
- [ ] 테스트 기업과 브랜드를 각각 가입시킵니다. 활동명·요금·대표 사진 등록 후 공개된 항목만 브랜드에서 확인합니다.
- [ ] 의뢰 → 견적 → 샘플 승인 → 본 촬영 → 한 컷 반려 → 재납품 → ZIP 다운로드를 진행합니다. 다른 브랜드의 접근이 차단되는지 확인합니다.
- [ ] Google·카카오·네이버의 실제 동의, 취소, 재로그인을 검증합니다. 콜백의 코드와 상태 값이 로그에 남지 않도록 로깅 설정을 검토합니다.
- [ ] 정식 출시 전에 계정 복구, 관리자 추가 인증, 악용 방지, 미사용 사진 정리, 용량 제한, DB와 사진의 복원 훈련을 완료합니다.

**장애 시** Cloud Run 배포 후 Hosting 단계가 실패하면 두 서비스의 버전이 다를 수 있습니다. Hosting의 이전 릴리스를 복원하고 Cloud Run 트래픽도 직전 정상 리비전으로 돌립니다. DB와 Storage 데이터는 자동으로 되돌아가지 않습니다. [데이터 복구 절차](postgresql.md)에 따라 신규 쓰기를 보존합니다.

## 로컬 시연 대화 열람

시연 서버를 시작할 때 사용할 열람 계정마다 12자 이상의 별도 비밀번호를 서버 프로세스 환경에 설정합니다. 화면의 열람자 1~6은 `PPA_DEMO_CHAT_VIEWER_PASSWORD_101`~`PPA_DEMO_CHAT_VIEWER_PASSWORD_106`에 대응합니다. 설정된 계정은 관리자 로그인 페이지의 **시연 대화 열람 로그인**에서 접속합니다. 기존 방식으로 발급된 열람 세션은 변경 적용 후 첫 시연 서버 시작 시 종료됩니다.

일반 관리자는 회원·구독, 프로젝트 요약, 고객센터 문의와 변경 이력을 확인할 수 있습니다. 시연 열람자는 저장된 미삭제 대화를 계정별로 조회할 수 있고 조회 기록은 변경 이력에 남습니다. 열람 기한은 2027년 1월 12일 0시(한국 시간)입니다.

## 개발자용 PostgreSQL 통합 테스트

운영과 분리된 로컬 PostgreSQL의 빈 `ppadeon_test`에 동일한 초기 SQL을 적용하고 전용 계정 암호를 설정합니다. 로컬 인증은 PostgreSQL 암호 파일 또는 테스트 전용 환경으로 제공합니다. 이 테스트는 실제 PostgreSQL에 테스트 회원과 프로젝트를 생성합니다. Storage와 소셜 계정 서버는 모의 응답을 사용합니다. 기존 SQLite 테스트와 별도 프로세스에서 실행합니다.

```powershell
Set-Location web
.\.venv\Scripts\python.exe -m pip install -r requirements-cloud.txt
$env:PGHOST = "127.0.0.1"
$env:PGPORT = "5432"
$env:PGDATABASE = "ppadeon_test"
$env:PGUSER = "ppadeon_api"
.\.venv\Scripts\python.exe -m pytest -q tests/cloud_flow.py
```
## 로컬 Supabase 시연

기존 시연 스키마 `ppadeon_demo_app`과 비공개 버킷 `ppadeon-demo-private`에 연결합니다. 먼저 시연 스키마의 `photos.content_digest` 적용 여부를 확인하세요.

웹 빌드를 마친 뒤 `PPA_DEMO=1`, `PPA_DEMO_POSTGRES=1`, `PPA_CLOUD=0`을 설정합니다. `PPA_DATA`는 기존 시연 DB 설정 파일 `.env.demo-db.json`과 `supabase-ca.crt`가 있는 폴더를 사용합니다. `PPA_ENV_FILE`은 시연 Supabase 연결 설정 파일을 가리킵니다. `PPA_PUBLIC_URL`은 `http://127.0.0.1:8719`로 설정합니다.

```powershell
python -m uvicorn server:app --host 127.0.0.1 --port 8719 --no-access-log
```

`GET /api/health`에서 `demoPostgres: true`로 연결 모드를 확인할 수 있습니다.

챗봇 문의 재시도를 사용하기 전에 [문의 접수 마이그레이션](../supabase/migrations/20261226000200_support_request_receipts.sql)을 적용합니다. 운영은 `ppadeon`과 `ppadeon_api`, 8719 시연은 `ppadeon_demo_app`과 `ppadeon_demo_api`를 사용합니다. `PPA_SUPPORT_SUPABASE_TEST=1`인 구형 시연에서는 문의가 저장되는 `ppadeon_chatbot_test`에도 같은 테이블을 적용합니다.
