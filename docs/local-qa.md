# 내부망 공동 테스트

**팀원**은 서버 담당자가 공유한 `https://서버IP:8715/`에 접속한다. 테스트 계정만 사용하고 실제 회원 정보나 고객 사진을 넣지 않는다. 서버 PC의 주소는 [웹](http://127.0.0.1:8715/) · [관리자](http://127.0.0.1:8715/admin) · [상태 확인](http://127.0.0.1:8715/api/health)이다. 다른 PC에서 127.0.0.1을 열면 자기 PC에 접속한다.

| 서버 담당자 작업 | 저장소 루트의 PowerShell 명령 |
|---|---|
| 현재 빌드로 이 PC에서만 시작 | `.\run-qa.cmd` |
| Wi-Fi 내부망 시작 (192.168.0.x/24) | `.\run-ppadeon-lan.cmd` |
| 주소 직접 지정 (예시) | `.\run-qa.cmd lan 192.168.0.123/24` |
| 웹 종료 | `.\run-qa.cmd stop` |
| DB와 사진 백업 및 복원 검사 | `.\run-qa.cmd backup` |
| DB 종료 (웹 종료 후) | `.\run-qa.cmd db-stop` |

**업데이트 순서**는 웹 종료 → 백업 → Git 백업 브랜치 → main 동기화 → 의존성 변경 시 재설치 → `.\run-local.cmd build` → 내부망 시작 → 상태 확인이다. 웹 종료 후 DB는 백업할 수 있도록 계속 실행된다. 이전 SQLite 시연용 `run-local.cmd`와 QA 서버는 동시에 실행하지 않는다. SQL은 서버 시작 시 아직 적용하지 않은 파일만 처리한다. 적용한 파일은 수정하지 않고 새 마이그레이션을 추가한다.

## 직접 가입해서 테스트하기

1. 로그인 화면에서 **브랜드 · 스튜디오 회원가입**을 선택한다. 서버 PC에서는 [QA 회원가입](http://127.0.0.1:8715/signup), 내부망에서는 QA 서버 주소 뒤에 `/signup`을 붙인다.
2. 역할을 고르고 테스트용 이름, 이메일, 12자 이상의 전용 비밀번호를 입력한다. `@qa.ppadeon.example`은 미리 만든 계정 전용이다. 사업자 정보를 포함하는 흐름은 **기업 회원가입**에서 확인한다.
3. 브랜드는 테스트 스튜디오에 의뢰할 수 있다. 스튜디오는 가입 후 입점 정보를 등록하고 관리자의 승인을 받으면 공개된다. 웹에서 포트폴리오는 대표 사진 포함 5~100장, 장당 20MB(20,000,000바이트)·3,200만 화소 이하의 JPG 또는 PNG를 선택한다. 테스트 촬영본과 프로젝트 제출 사진은 장당 12MB 제한을 유지한다.

로컬 PostgreSQL QA 서버에서 새로 가입하는 계정은 이메일·기업·소셜 모두 QA로 분류한다. 기존 계정의 구분은 바뀌지 않는다. 일반 계정은 QA 스튜디오에 의뢰할 수 없다. 직접 가입한 비밀번호는 관리자 조회용으로 보관하지 않는다.

## 관리자와 프로젝트 채팅 QA

- 서버 PC에서 [운영 현황](http://127.0.0.1:8715/admin)을 연다. 전체·실회원·QA 범위는 회원, 입점 심사, 프로젝트에 적용된다. 기업 도입문의와 변경 이력은 전체 기준으로 최근 100건을 검색한다.
- 납기 주의는 진행 중인 의뢰 중 한국 날짜 기준으로 확정 납기가 지났거나 오늘부터 3일 안에 도래하는 건이다. 희망일과 검토 중인 견적은 제외한다.
- 단계별 막대를 누르면 프로젝트 목록이 바뀐다. 의뢰 번호는 `#51` 형태로 정확히 검색할 수 있다. 업체명을 누르면 해당 회원의 관리 화면으로 이동한다.
- CSV에는 현재 검색과 필터에 맞는 모든 페이지가 포함된다. 업체명이 들어가므로 내부에서만 공유한다. 비공개 의뢰 제목, 채팅, 사진, 계정 비밀번호는 포함되지 않는다.
- 서로 다른 브라우저에서 브랜드와 스튜디오로 로그인하고 같은 프로젝트의 채팅을 연다. 의뢰별로 대화가 분리된다. 새 채팅 테이블은 `20261230000100_project_messages.sql`로 추가되며, 업데이트 후 새로 만든 QA 백업에 대화 기록도 포함된다.

## 새 서버 PC 설치

1. Windows에서 Git for Windows(OpenSSL 포함), Python 3.13, Node.js 24 및 npm을 준비한다. Python 가상환경에 PostgreSQL 드라이버를 포함해 설치한다.

```powershell
py -3.13 -m venv web\.venv
.\web\.venv\Scripts\python.exe -m pip install -r web\requirements-cloud.txt
.\run-local.cmd build
```

2. 다음 중 하나의 DB 방식을 선택한다. 두 방식 모두 127.0.0.1의 포트 55432와 전용 DB `ppadeon_local`을 사용한다. 웹은 Windows에서 실행하고 DB만 선택하므로 다른 PC는 PostgreSQL을 설치할 필요가 없다.

- **Windows PostgreSQL 17**은 `$env:PPA_PG_BIN = 'C:\Program Files\PostgreSQL\17\bin'`처럼 도구 경로를 지정하고 `.\run-qa.cmd init`을 실행한다. 이미 설치된 서버와 별도 클러스터를 사용한다. 이 프로젝트에 포함된 로컬 도구 경로가 있으면 자동 인식한다.
- **Docker Compose**는 Docker Desktop 실행 후 `.\web\.venv\Scripts\python.exe localqa\database.py compose-init`으로 시작한다. [Compose 파일](../localqa/compose.yaml)의 DB 볼륨과 비밀번호 파일을 함께 보존한다. 기존 Windows 클러스터에서는 전환이 차단된다.

3. 빈 DB는 `.\run-qa.cmd create-admin`으로 `admin@ppadeon.local`의 로컬 전용 비밀번호를 설정한다. 기존 QA 백업을 복원한다면 계정을 생성하기 전에 아래 복원을 진행한다. 회원·의뢰 데이터와 비밀번호는 Git에 포함하지 않는다.
4. 내부망 서버를 시작한다. `/api/health`에서 `database=postgresql`, `storage=local`, `cloud=false`를 확인한다. API는 `ppadeon_api` 권한만 사용한다.

## 네트워크와 인증

- 서버는 루프백 HTTP와 지정한 사설 IPv4의 HTTPS에만 바인딩한다. 허용 대역은 /24 또는 더 좁은 범위다. 관리자 로그인은 기본적으로 서버 PC에서만 가능하다. 필요한 경우 담당자가 `QA_ADMIN_IP`에 내부망 IP 하나를 지정할 수 있다. `run-ppadeon-lan.cmd`는 환경 변수가 없으면 로컬 `runtime/qa-admin-ip.txt` 첫 줄을 사용한다. QA 비밀번호 확인과 보고서 다운로드는 계속 서버 PC 전용이다.
- 자체 서명 인증서를 사용한다. 담당자는 실행 창에 나온 SHA-256 지문과 `runtime/localqa/lan-서버IP.crt` 공개 인증서를 별도 채널로 전달한다. 팀원은 지문이 일치하는지 확인 후 조직에서 허용하는 방식으로 해당 서버 인증서를 신뢰한다. 개인 키 파일은 공유하지 않는다. 주소나 인증서가 바뀌면 다시 확인한다.
- 방화벽에서 차단될 때 서버를 실행한 상태에서 관리자 PowerShell로 `.\localqa\allow-lan.ps1 -Address 192.168.0.123`을 실행한다. 실제 IP로 바꾼다. 이 도우미는 /24 전용이다. 같은 명령 뒤에 `-Remove`를 추가하면 규칙을 삭제한다. 공용 장소의 Wi-Fi에서는 팀 서버를 실행하지 않는다.
- QA 서버는 루트 `.env`에서 소셜 로그인 설정과 이미지 검색용 `SERPAPI_API_KEY`를 읽는다. 클라우드 LLM을 사용할 때는 팀 전용 `PPA_QA_OPENAI_API_KEY`와 팀 API 계정에서 사용할 수 있는 모델 ID `PPA_QA_OPENAI_MODEL`을 설정하고 서버를 재시작한다. 모델 요청에는 사용자 질문, 대화 기록과 업무 답변에 필요한 프로젝트·스튜디오 문맥이 포함될 수 있다. 실제 키는 서버에만 보관한다. 가입 및 로그인 기록은 로컬 PostgreSQL에 저장된다.

### 소셜 로그인 테스트

서버 담당자는 [환경 변수 예시](../.env.example)의 `PPA_GOOGLE_`, `PPA_KAKAO_`, `PPA_NAVER_`로 시작하는 `CLIENT_ID`와 `CLIENT_SECRET` 여섯 항목만 루트 `.env`에 설정한다. Google은 웹 애플리케이션 ID, 카카오는 REST API 키, 네이버는 PC 웹 클라이언트 ID를 사용한다. 키를 팀원에게 전달하거나 Git에 올리지 않는다.

각 개발자 콘솔에 테스트할 주소를 한 줄씩 등록한다. 내부망 주소는 예시이며 실제 서버 IP와 인증서가 일치하고 해당 제공자가 주소 등록을 허용해야 한다.

| 제공자 | 서버 PC 콜백 | 내부망 콜백 예시 |
|---|---|---|
| Google | `http://127.0.0.1:8715/api/social/google/callback` | [Google 정책](https://developers.google.com/identity/protocols/oauth2/web-server)에 따라 사설 IP는 사용할 수 없다. |
| 카카오 | `http://127.0.0.1:8715/api/social/kakao/callback` | `https://192.168.0.186:8715/api/social/kakao/callback` |
| 네이버 | `http://127.0.0.1:8715/api/social/naver/callback` | `https://192.168.0.186:8715/api/social/naver/callback` |

설정 변경 후 `.\run-qa.cmd stop`으로 종료하고 `.\run-ppadeon-lan.cmd`로 다시 시작한다. [설정 확인](http://127.0.0.1:8715/api/social/providers)의 `true`는 서버가 필요한 값을 읽었다는 뜻이다. [로그인 화면](http://127.0.0.1:8715/login)에서 테스트 계정으로 동의 → 최초 가입 → 로그아웃 → 재로그인까지 확인한다. 제공자 설정이나 테스트 계정 권한에 따라 인증이 거부될 수 있다.

### 챗봇의 Pinterest 촬영 레퍼런스 검색

1. 서버 담당자가 QA 서버의 저장소 루트 `.env`에 `SERPAPI_API_KEY=` 항목을 추가하고 팀 QA용 SerpApi 키를 입력한다. [.env.example](../.env.example)에는 빈 값만 둔다. 실제 키는 서버에만 저장한다.
2. [위 업데이트 순서](#내부망-공동-테스트)에 따라 QA 웹을 종료하고 변경을 적용한 뒤 `.\run-local.cmd build`로 웹을 빌드한다. `.\run-ppadeon-lan.cmd`로 시작하면 루트 `.env`를 읽는다. 서버에서 `serpapi.com`으로 HTTPS 요청을 보낼 수 있어야 한다.
3. 팀원은 공유된 QA 주소에서 일반 브랜드 계정으로 로그인한다. 일반 브랜드 계정에는 관리자 권한이나 QA 전용 계정 설정이 필요 없다. 챗봇 입력창에 **따듯한 무드의 바지 래퍼런스 찾아줘**라고 보내고 Pinterest 사진 카드와 원본 핀 링크를 확인한다. 결과는 검색 시점에 따라 달라지며 최대 6개다.

검색어에는 `site:pinterest.com`이 붙는다. 의류·잡화·이너웨어의 대표 품목, 색상과 소재를 인식해 짧은 영어 검색어로 변환한다. 품목이 명확하면 제목에서 품목을 확인할 수 있는 핀만 사용하고, 색상과 소재가 제목에서 확인되는 결과를 우선한다. 표시할 결과가 없으면 색상과 소재를 유지하며 검색어를 한 번 줄여 다시 검색한다. 키 미설정, 호출 한도 초과, 결과 없음 등의 경우에는 **Google 이미지에서 더 보기** 버튼을 사용할 수 있다. Pinterest 개발자 앱 인증은 이 검색에 필요 없다.

## 스튜디오 포트폴리오와 ZIP 납품

- 팀원은 최신 main을 받고 공동 QA 서버에 접속한다. 개인 PC에서 사진을 다시 넣을 필요가 없다. Git에는 #28의 WebP 예시와 코드만 포함하며 `사진/`, `runtime/`, QA 계정 보관 파일은 제외한다.
- 스튜디오 검색과 관리자 회원 관리에서 폴더 코드로 찾는다. 잡화 A 8곳, 남성 의류 M 10곳, 아웃도어 O 6곳, 잠옷 P 6곳, 여성 의류 W 10곳, 키즈 K 6곳으로 총 46곳이다. 테스트 브랜드로 로그인해야 QA 스튜디오와 거래할 수 있다.
- 홈과 탐색 화면에는 공개된 회원 스튜디오만 표시한다. 기존 체험관 데이터는 서버 시작 시 생성하거나 조회하지 않는다. 새 입점 신청을 승인하면 목록에 추가된다.
- 활성 스튜디오의 **프로그램 설치** 메뉴에서 Windows용 ZIP 제작 도구를 받는다. 옷결 편집기는 별도 설치본이며 Python 3.12와 모델 등 assets.json의 6개 파일을 따로 준비해야 한다. 설치 파일은 로그인 후 내려받고 로컬 도구는 오프라인에서도 쓸 수 있다.
- 샘플 승인과 본 촬영 시작 후 **컷별 납품** 또는 **ZIP 일괄 납품**을 선택한다. ZIP은 JPG·PNG만 허용하며 한 장당 24MB·3,200만 화소, 합계 100장·5억 화소, 압축 전후 각각 128MB 이하로 제한한다. 브랜드가 ZIP 전체를 검수한다. 수정 요청 시 전체 ZIP을 다시 제출한다. 발주당 최대 10버전이다. 기존 버전도 해당 발주 양측의 활성 계정만 내려받을 수 있다. 납품 사진의 EXIF는 유지되므로 위치 정보 등을 먼저 확인한다.

### 서버 담당자용 일괄 등록

**기존 40곳을 유지하고 키즈 6곳만 등록할 때**는 먼저 DB·사진을 백업하고 같은 Windows 사용자의 암호화 계정 파일도 별도로 보관한다. `사진/Studio_KIDS_30/index.csv`와 K01~K06 폴더의 PNG 30장이 필요하다. 첫 검사 결과가 정상일 때만 적용한다.

```powershell
.\run-qa.cmd backup
.\web\.venv\Scripts\python.exe -B localqa/import_portfolios.py --kids-only
.\web\.venv\Scripts\python.exe -B localqa/import_portfolios.py --kids-only --apply
```

키즈만 다시 적용하면 41~46번 QA 로그인에 연결된 포트폴리오와 소개, 상품 및 가격이 갱신된다. 로그인 번호는 DB 회원번호와 다르다. 회원 관리의 비밀번호 조회는 서버 PC에서 관리자 재인증 후에만 가능하다.

**전체 등록**은 키즈 폴더가 있으면 46곳, 없으면 기존 40곳을 대상으로 한다.

이 절차는 기존 Windows QA 서버의 20개 스튜디오와 10개 브랜드를 기준으로 한다. 먼저 `.\run-qa.cmd backup`을 실행한다. `사진/Studio_*/index.csv`와 코드별 PNG 5장을 준비한다. 다음 명령은 사진 목록과 대상 계정을 먼저 확인한다.

```powershell
.\web\.venv\Scripts\python.exe -B localqa/import_portfolios.py
```

적용하려면 명령 끝에 `--apply`를 붙인다. 기존 계정의 이름, 지역, 비밀번호와 발주 이력은 유지한다. **전체 등록을 재실행하면 전체 QA 포트폴리오와 소개, 상품 및 가격이 예시 기준으로 교체된다.** 첫 실행에는 `../QA-members/accounts.clixml`의 30개 계정에 신규 스튜디오 계정을 더해 같은 Windows 사용자 전용 `runtime/localqa/accounts.clixml`을 만든다. 서버를 재시작한다. 계정 보관 파일은 DB 백업과 별개이며 Git이나 메신저로 공유하지 않는다.

원본 PNG는 비공개로, 메타데이터를 제거한 표시용 JPG는 공개 포트폴리오로 등록한다. 사진과 회원의 연결은 PostgreSQL의 `photos.owner` 및 `users.profile`에 저장된다. 매핑 검증용 파일은 `runtime/localqa/portfolio-map.csv`다. 실제 납품 ZIP은 `photos/deliveries/`에 따로 보관하며 UUID 및 검수 기록은 `jobs.doc`에 있다. 일반 실행은 로컬 파일만 사용한다. [AWS 이전 리허설과 보안 변경](aws-transition.md)은 별도 절차로 확인한다.

## 백업과 복구

`runtime/localqa/`는 Git에서 제외한다. 하위의 `pgdata`는 Windows DB, `photos`는 원본 사진, `backups`는 날짜별 백업이다. 백업에는 암호 해시가 포함되므로 서버 담당자가 별도 보호된 장소에 보관한다. 로그인 세션, 임시 인증 값, 접속 시도 기록, DB 접속 비밀번호, 인증서 개인 키는 백업에 넣지 않는다.

백업은 같은 마이그레이션 버전의 빈 QA 서버로만 복원한다. 웹을 종료하고 DB만 시작한 상태에서 명령을 사용한다. 백업마다 임시 테이블 적재, 행 수와 사진 참조 및 SHA-256 검사를 수행한다.

```powershell
.\web\.venv\Scripts\python.exe localqa\backup.py check 경로\백업.zip
.\web\.venv\Scripts\python.exe localqa\backup.py restore 경로\백업.zip
```

기존 QA SQLite를 처음 이관할 때만 `.\web\.venv\Scripts\python.exe localqa\database.py import 경로\web.sqlite`를 사용한다. 원본 서버를 종료하고 DB와 사진이 같은 폴더에 있는지 확인한다. 회원이 이미 있는 DB에는 이관을 거부한다. 운영 DB에는 이 도구를 사용하지 않는다.
