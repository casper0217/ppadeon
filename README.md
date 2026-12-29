![빠던 | 제품 촬영 의뢰부터 컷별 검수와 납품까지. 승인 샘플과 제출본을 비교하는 실제 시연 화면](docs/images/ppadeon.webp)

# 빠던 · PPADEON

브랜드와 스튜디오가 **어떤 제품을 언제, 얼마에, 어떤 기준으로 촬영할지** 합의하고 결과물을 검수하는 웹 플랫폼입니다. 브랜드가 승인한 샘플을 본 촬영의 기준으로 삼고, 반려된 컷만 다시 제출해 최종 승인본을 내려받습니다.

[AWS 이전 준비와 보안 변경](docs/aws-transition.md) · [팀 Git 작업 순서](docs/team-git.md) · [웹 설치와 시연](web/README.md) · [스튜디오 작업 안내](docs/integration.md) · [Firebase·Supabase 배포](docs/deployment.md) · [데이터 이전](docs/postgresql.md) · [예시 사진 출처](web/PHOTOS.md)

> **현재 팀 테스트**　[로컬 PostgreSQL 실행과 백업](docs/local-qa.md) · [서버 PC](http://127.0.0.1:8715/) · [서버 PC 관리자](http://127.0.0.1:8715/admin)
>
> 팀원은 담당자가 공유한 내부망 HTTPS 주소로 접속합니다. 로그인과 촬영 의뢰는 PostgreSQL에, 사진은 서버 PC의 별도 폴더에 저장합니다. Git 동기화와 클라우드 배포는 별개입니다.

## 내부망 테스트 구성

```mermaid
flowchart LR
    A["브랜드 · 스튜디오"] -->|HTTPS 8715| B["QA 서버 PC · React + FastAPI"]
    C["서버 PC 관리자"] -->|127.0.0.1| B
    B --> D["PostgreSQL 17 · 127.0.0.1:55432"]
    B --> E["사진 폴더 · runtime/localqa/photos"]
```

## 클라우드 배포 구성

```mermaid
flowchart LR
    A["브랜드 · 스튜디오 · 관리자"] --> B["Firebase Hosting<br/>React 웹"]
    B -->|/api/**| C["Cloud Run<br/>FastAPI · 로그인과 권한 확인"]
    C --> D["Supabase PostgreSQL<br/>회원 · 견적 · 검수"]
    C --> E["Supabase Storage<br/>비공개 사진"]
```

[배포 절차](docs/deployment.md) · [호스팅 설정](firebase.json) · [DB 초기 스키마](supabase/migrations/20261224000100_ppadeon.sql) · [배포 스크립트](deploy/firebase.ps1)

PowerShell에서 `.\deploy\firebase.ps1`을 실행하면 빌드와 로컬 테스트만 수행합니다. 클라우드 배포는 별도의 `-Deploy` 옵션으로 실행합니다.

## 한 프로젝트가 끝나는 과정

```mermaid
flowchart TD
    A["브랜드 · 스튜디오 선택 및 제품별 촬영 의뢰"] --> B["스튜디오 · 견적과 일정 제안"]
    B --> C{"브랜드 · 조건 확정"}
    C -->|변경 요청| B
    C -->|확정| D["제품 전달 및 수령"]
    D --> E["스튜디오 · 샘플 촬영 및 제출"]
    E --> F{"브랜드 · 샘플 검토"}
    F -->|수정 요청| E
    F -->|승인| G["스튜디오 · 본 촬영 및 편집"]
    G --> H["웹 또는 로컬 도구로 컷 제출"]
    H --> I{"브랜드 · 승인 샘플과 컷별 비교"}
    I -->|반려 컷 있음| J["스튜디오 · 해당 컷만 수정"]
    J --> H
    I -->|전부 승인| K["승인본 ZIP 다운로드 및 필요 시 제품 반환"]
    classDef brand fill:#ecf2ff,stroke:#6388e7,color:#183b88
    classDef studio fill:#e5f8f3,stroke:#439c8d,color:#12524a
    class A,C,F,I brand
    class B,E,G,J studio
```

| 사용자 | 작업 공간 | 주요 업무 |
| --- | --- | --- |
| 브랜드 | `/brand` | 스튜디오 탐색·북마크, 필수 컷과 예산 지정, 견적 확정, 샘플 승인, 컷별 검수 |
| 스튜디오 | `/studio` | 활동명·전문 분야별 단가·포트폴리오 등록, 일정과 비용 제안, 샘플 제출, 본 촬영, 반려 컷 재제출 |
| 플랫폼 관리자 | `/admin` | 기업 문의 확인, 회원과 구독 상태 관리, 작업 기록 조회 |

## 웹과 스튜디오 PC의 연결

스튜디오에서 원본과 PSD를 보관하고, 제출할 JPG·PNG만 선택합니다. 웹에서 직접 제출하거나 웹 서버가 실행 중인 PC에서 로컬 도구를 사용할 수 있습니다.

| 구성 | 역할 | 환경 |
| --- | --- | --- |
| [빠던 웹](web/) | 브랜드·스튜디오·관리자 화면과 프로젝트 API | React · TypeScript · Vite · FastAPI · PostgreSQL / SQLite |
| [옷결 4.0 시험판](otgyeol/) | 촬영 PC에서 배경 제거, 고정핀·집게 보정, 이미지 저장 | Windows x64 · Python 3.12 · 별도 모델 파일 |
| [사진 검사 도구](docs/photo-validation.md) | 하위 폴더까지 형식·크기·해상도 검사. 파일 변경 및 전송 없음 | 웹 Python 환경 |
| [납품 도구](docs/local-photo-delivery.md) | 프로젝트의 컷 번호 확인 후 선택한 파일을 웹 API로 제출 | 웹 서버 PC의 명령줄 |
| [최종 승인본 ZIP](docs/approved-delivery-zip.md) | 브랜드 담당자가 각 필수 컷의 최신 승인본을 한 번에 받기 | 로그인한 브랜드의 브라우저 |

사진은 장당 **12MB·3,200만 화소 이하**입니다. 테더 촬영 감지와 옷결에서 웹으로의 자동 전송은 아직 지원하지 않습니다.

## 빠른 시작

Windows에서 Python 3.13, Node.js 24, npm을 준비하고 저장소 루트에서 실행합니다. 웹 시연에는 옷결 모델 파일이 필요하지 않습니다.

```powershell
Set-Location web
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm ci
npm run build
.\run-demo.cmd
```

[시연 홈 열기](http://127.0.0.1:8715/) → **회원가입/로그인** → **브랜드**를 선택해 스튜디오 온도에 의뢰합니다. 우측 상단 계정 메뉴에서 **스튜디오**로 전환해 견적을 제안하고, 브랜드로 돌아가 확정합니다. 이후에는 [시연 순서](web/README.md#시연-순서)를 따라갑니다.

| 실행 방식 | 시작과 종료 | 데이터 위치 |
| --- | --- | --- |
| 이 PC에서 역할별 체험 | `web/run-demo.cmd` 실행 후 종료할 때 `Ctrl+C` | `web/data/demo-v24/` |
| 팀 내부망 테스트 | 서버 담당자만 [run-ppadeon-lan.cmd](run-ppadeon-lan.cmd) 실행 · 종료는 `run-qa.cmd stop` | `runtime/localqa/` |

두 모드는 **8715 포트**를 번갈아 사용합니다. 내부망 주소는 지원되는 Wi-Fi 환경에서 실행 창에 표시됩니다. 테스트에는 가상 계정과 공개 가능한 사진만 사용합니다.

<details>
<summary><strong>옷결 4.0 별도 설치</strong></summary>

Windows x64에서 웹과 다른 가상환경을 사용합니다. 저장소 루트에서 아래 명령을 실행합니다. 예시 경로는 별도로 받은 옷결 실행 패키지의 `app` 폴더로 변경합니다.

```powershell
Set-Location otgyeol
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe install_assets.py D:/Otgyeol4/app
.\.venv\Scripts\python.exe check_runtime.py
.\.venv\Scripts\python.exe app/start.py
```

설치 도구가 모델 4개와 비교용 이미지 3개의 체크섬을 검증합니다. 편집기는 로컬 브라우저에서 열립니다. Photoshop 연동은 PSD 저장 후 파일 → 스크립트 → 찾아보기에서 [Otgyeol-Photoshop.jsx](otgyeol/Otgyeol-Photoshop.jsx)를 선택합니다. Photoshop 실환경 검증은 남아 있습니다.

</details>

## 개발 문서

- [웹 설정·소셜 로그인·테스트](web/README.md) · [웹과 옷결 통합 점검표](docs/integration.md)
- [PostgreSQL 이전 범위와 배포 승인 기준](docs/postgresql.md)
- 이전 기록　[v2.3 점검](docs/web-v2.3.md) · [v2.2 기획서](docs/v2.2/기획서-v2.2.md) · [환경 점검](docs/v2.2/환경-점검.md) · [개발 프롬프트](docs/v2.2/개발-프롬프트.md)
