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
4. 내부망 서버를 시작한다. `/api/health`에서 `database=postgresql`, `storage=local`, `cloud=false`를 확인한다. 체험관은 저장소의 가상 예시 46곳으로 구성된다. API는 `ppadeon_api` 권한만 사용한다.

## 네트워크와 인증

- 서버는 루프백 HTTP와 지정한 사설 IPv4의 HTTPS에만 바인딩한다. 허용 대역은 /24 또는 더 좁은 범위다. 관리자 로그인과 QA 비밀번호 확인, 보고서 다운로드는 서버 PC 전용이다. 서버의 QA 비밀번호 확인은 기존 Windows 사용자로 보관한 저장소 바깥의 `../QA-members/accounts.clixml`이 있을 때만 작동한다.
- 자체 서명 인증서를 사용한다. 담당자는 실행 창에 나온 SHA-256 지문과 `runtime/localqa/lan-서버IP.crt` 공개 인증서를 별도 채널로 전달한다. 팀원은 지문이 일치하는지 확인 후 조직에서 허용하는 방식으로 해당 서버 인증서를 신뢰한다. 개인 키 파일은 공유하지 않는다. 주소나 인증서가 바뀌면 다시 확인한다.
- 방화벽에서 차단될 때 서버를 실행한 상태에서 관리자 PowerShell로 `.\localqa\allow-lan.ps1 -Address 192.168.0.123`을 실행한다. 실제 IP로 바꾼다. 이 도우미는 /24 전용이다. 같은 명령 뒤에 `-Remove`를 추가하면 규칙을 삭제한다. 공용 장소의 Wi-Fi에서는 팀 서버를 실행하지 않는다.
- 외부 클라우드 환경 설정을 자동으로 가져오지 않는다. 인터넷 소셜 로그인과 유료 AI 호출을 제외하고 이메일 계정으로 검증한다. 운영 데이터에 자동 반영되지 않는다.

## 백업과 복구

`runtime/localqa/`는 Git에서 제외한다. 하위의 `pgdata`는 Windows DB, `photos`는 원본 사진, `backups`는 날짜별 백업이다. 백업에는 암호 해시가 포함되므로 서버 담당자가 별도 보호된 장소에 보관한다. 로그인 세션, 임시 인증 값, 접속 시도 기록, DB 접속 비밀번호, 인증서 개인 키는 백업에 넣지 않는다.

백업은 같은 마이그레이션 버전의 빈 QA 서버로만 복원한다. 웹을 종료하고 DB만 시작한 상태에서 명령을 사용한다. 백업마다 임시 테이블 적재, 행 수와 사진 참조 및 SHA-256 검사를 수행한다.

```powershell
.\web\.venv\Scripts\python.exe localqa\backup.py check 경로\백업.zip
.\web\.venv\Scripts\python.exe localqa\backup.py restore 경로\백업.zip
```

기존 QA SQLite를 처음 이관할 때만 `.\web\.venv\Scripts\python.exe localqa\database.py import 경로\web.sqlite`를 사용한다. 원본 서버를 종료하고 DB와 사진이 같은 폴더에 있는지 확인한다. 회원이 이미 있는 DB에는 이관을 거부한다. 운영 DB에는 이 도구를 사용하지 않는다.
