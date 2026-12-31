<a id="top"></a>

![빠던 · 제품 촬영 의뢰부터 컷별 검수와 납품까지](docs/images/ppadeon.webp)

<p align="center">
  <a href="#빠른-시작"><strong>빠른 시작</strong></a> ·
  <a href="#촬영-진행-순서">촬영 흐름</a> ·
  <a href="docs/local-qa.md">공동 QA</a> ·
  <a href="#팀-작업과-브랜치-선택">팀 Git</a> ·
  <a href="docs/aws-transition.md">AWS 이전</a>
</p>

# 빠던 · 제품 촬영 협업 플랫폼

브랜드는 스튜디오나 프리랜서에게 **직접 의뢰**하거나 **공개 의뢰**로 여러 팀의 제안을 비교합니다. 승인한 테스트 촬영본을 기준으로 본 촬영 결과를 한 컷씩 검수하고, 최종 승인본을 ZIP으로 받습니다.

| 브랜드 · 제안 비교 | 프리랜서 · 일감 찾기 |
| :--- | :--- |
| [<img src="docs/images/proposals.webp" width="430" alt="두 촬영팀의 포트폴리오, 총 견적, 테스트 촬영일과 납기를 나란히 비교하는 화면">](docs/images/proposals.webp) | [<img src="docs/images/freelance.webp" width="430" alt="프리랜서 등록과 일감 찾기가 있는 빠던 프리랜서 홈">](docs/images/freelance.webp) |

<sub>로컬 QA 화면 · 이미지 클릭 시 확대 · [AI 예시 사진 출처](web/PHOTOS.md)</sub>

## 촬영 진행 순서

| 단계 | 브랜드 | 촬영팀 |
| :--- | :--- | :--- |
| **의뢰** | 품목·필수 컷·예산·일정 등록 | 직접 의뢰 확인 또는 공개 의뢰 지원 |
| **견적** | 촬영팀 선정 후 견적·일정 확정 | 테스트 촬영일·납기·추가 비용 제안 |
| **테스트 촬영** | 촬영 방향 승인 또는 수정 요청 | 제품 수령 후 테스트 촬영본 제출 |
| **본 촬영 및 검수** | 기준 사진과 비교해 컷별 승인·반려 | 촬영·편집 후 제출, 반려 컷만 수정 |
| **납품** | 최종 승인본 ZIP 다운로드 | 납품 완료 후 필요 시 제품 반환 |

<details>
<summary><strong>직접 의뢰와 공개 의뢰가 프로젝트로 이어지는 과정</strong></summary>

```mermaid
flowchart TD
    A["브랜드 · 새 촬영 의뢰"] -->|직접 의뢰| B["스튜디오 또는 프리랜서 선택"]
    A -->|공개 의뢰| C["촬영팀별 비공개 제안"]
    C --> D["브랜드 · 제안 비교 후 한 팀 선정"]
    B --> E["프로젝트 · 1:1 채팅"]
    D --> E
    E --> F["촬영팀 · 견적과 일정 제안"]
    F --> G{"브랜드 · 조건 확정"}
    G -->|변경 요청| F
    G -->|확정| H["제품 전달 및 수령"]
    H --> I["촬영팀 · 테스트 촬영본 제출"]
    I --> J{"브랜드 · 테스트 촬영 검토"}
    J -->|수정 요청| I
    J -->|승인| K["촬영팀 · 본 촬영 및 편집"]
    K --> L["컷별 사진 제출"]
    L --> M{"브랜드 · 컷별 검수"}
    M -->|반려| N["촬영팀 · 해당 컷만 수정"]
    N --> L
    M -->|전부 승인| O["승인본 ZIP 다운로드 · 필요 시 제품 반환"]
    classDef brand fill:#e5efff,stroke:#7097d0,color:#153459
    classDef team fill:#e7f8f3,stroke:#439c8d,color:#12524a
    class A,B,D,G,J,M brand
    class C,F,I,K,N team
```

공개 의뢰의 제안 금액은 다른 지원자에게 보이지 않습니다. 선정된 팀과 브랜드만 프로젝트 채팅에 참여하며, 견적과 일정은 프로젝트에서 다시 확정합니다.

</details>

## 빠른 시작

**팀 QA에 참여하려면** 서버 담당자가 공유한 `https://서버IP:8715/`를 엽니다. [공동 QA 가이드](docs/local-qa.md)에서 가입, 의뢰, 지원, 채팅 순서를 확인할 수 있습니다.

**내 PC에서 체험하려면** Windows에 Python 3.13, Node.js 24와 npm을 준비하고 저장소 루트의 PowerShell에서 실행합니다. 옷결 모델 파일 없이 웹만 실행할 수 있습니다.

```powershell
Set-Location web
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm ci
npm run build
.\run-demo.cmd
```

[시연 홈](http://127.0.0.1:8715/)에서 **회원가입/로그인 → 브랜드 체험**을 선택해 스튜디오 온도에 촬영을 의뢰합니다. 계정 메뉴에서 스튜디오로 전환해 견적을 제안하고, 브랜드로 돌아와 확정합니다.

| 환경 | 시작 | 종료 |
| :--- | :--- | :--- |
| 개인 시연 | [web/run-demo.cmd](web/run-demo.cmd) | `Ctrl+C` |
| 공동 QA | [run-ppadeon-lan.cmd](run-ppadeon-lan.cmd) | `run-qa.cmd stop` |

> 두 환경은 **8715 포트**를 공유하므로 한 PC에서 한 번에 하나만 실행합니다. 서버 담당자는 [최초 설치 절차](docs/local-qa.md#새-서버-pc-설치)를 따릅니다. 테스트에는 가상 계정과 공개 가능한 사진만 사용합니다.

<details>
<summary><strong>역할별 화면과 테스트 동선</strong></summary>

가입 후 **회원 정보 등록**에서 활동 유형을 선택합니다. 스튜디오와 프리랜서는 프로필과 포트폴리오를 등록하고 관리자의 승인을 받으면 공개 의뢰에 지원할 수 있습니다.

| 역할 | 주요 경로 | 확인할 기능 |
| :--- | :--- | :--- |
| 브랜드 | `/brand` · `/requests` | 스튜디오 탐색과 북마크, 직접 의뢰, 제안 비교와 선정, 검수 |
| 스튜디오 | `/studio` · `/profile` | 전문 분야와 단가 설정, 견적 제안, 촬영본 제출 |
| 프리랜서 | `/freelance` · `/profile` | 직군과 직무, 개인 또는 팀, 작업 조건과 포트폴리오 등록 |
| 촬영팀 공통 | `/board` · `/applications` | 공개 의뢰 탐색, 지원, 선정 결과 확인 |
| 플랫폼 관리자 | `/admin` | 입점 심사, 회원과 구독 관리, 도입 문의와 변경 이력 확인 |

서버 PC에서 열기　[홈](http://127.0.0.1:8715/) · [관리자](http://127.0.0.1:8715/admin) · [API 상태](http://127.0.0.1:8715/api/health)

</details>

## 서비스 구성

| 구성 | 현재 공동 QA | AWS 이전 계획 |
| :--- | :--- | :--- |
| [웹과 API](web/) | React · TypeScript · Vite · FastAPI | EC2에서 Caddy와 FastAPI 컨테이너 실행 |
| [회원과 프로젝트](docs/postgresql.md) | PostgreSQL 17 | RDS for PostgreSQL 17 |
| [촬영본과 납품 파일](docs/aws-transition.md) | 서버 PC의 사진 폴더 | 비공개 S3 버킷 |

<details>
<summary><strong>내부망 접속 구조와 데이터 저장 위치</strong></summary>

- **공동 QA**는 `runtime/localqa/`를 사용합니다. DB는 `127.0.0.1:55432`에 연결하고 파일은 `runtime/localqa/photos/`에 저장합니다.
- **개인 시연**은 `web/data/demo-v24/`에서 SQLite와 사진 파일을 따로 관리합니다.

```mermaid
flowchart LR
    A["브랜드 · 스튜디오 · 프리랜서"] -->|HTTPS 8715| B["QA 서버 PC<br/>React + FastAPI"]
    C["서버 PC 관리자"] -->|127.0.0.1| B
    B --> D["PostgreSQL 17<br/>회원 · 의뢰 · 채팅 · 검수"]
    B --> E["로컬 저장소<br/>사진 · 납품 ZIP"]
```

</details>

<details>
<summary><strong>촬영팀의 사진 제출 방법과 업로드 한도</strong></summary>

원본과 PSD는 촬영 PC에 보관하고 제출용 JPG·PNG를 선택합니다. 웹에서 직접 올리거나 웹 서버가 실행 중인 PC에서 납품 도구를 사용합니다.

| 구분 | 수량 | 장당 제한 |
| :--- | :--- | :--- |
| 스튜디오 포트폴리오 | 5~100장 | 20MB |
| 프리랜서 포트폴리오 | 1~100장 | 20MB |
| 테스트 촬영본과 프로젝트 제출본 | 의뢰서에 지정한 컷 | 12MB |

사진은 3,200만 화소 이하여야 합니다. [사진 검사 도구](docs/photo-validation.md)는 하위 폴더까지 형식·크기·해상도를 확인합니다. [납품 도구](docs/local-photo-delivery.md)로 컷 번호를 지정해 제출하면 브랜드 담당자가 [컷별 최신 승인본을 ZIP으로 다운로드](docs/approved-delivery-zip.md)할 수 있습니다.

</details>

<details>
<summary><strong>옷결 4.0 시험판 설치와 Photoshop 연결</strong></summary>

[옷결](otgyeol/)은 촬영 PC에서 배경을 제거하고 고정핀·집게를 보정하는 편집 도구입니다. 테더 촬영 감지와 옷결에서 웹으로의 자동 전송은 아직 지원하지 않습니다. [웹과 옷결 통합 점검표](docs/integration.md)에서 연동 범위를 확인할 수 있습니다.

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

<details>
<summary><strong>이전 배포 구성 · Firebase와 Supabase</strong></summary>

현재 공동 QA는 로컬 PostgreSQL과 서버 PC의 사진 폴더를 사용합니다. 기존 클라우드 구성은 이전 배포를 확인할 때 참고합니다.

```mermaid
flowchart LR
    A["브랜드 · 스튜디오 · 관리자"] --> B["Firebase Hosting<br/>React 웹"]
    B -->|/api/**| C["Cloud Run<br/>FastAPI · 로그인과 권한 확인"]
    C --> D["Supabase PostgreSQL<br/>회원 · 견적 · 검수"]
    C --> E["Supabase Storage<br/>비공개 사진"]
```

[배포 절차](docs/deployment.md) · [호스팅 설정](firebase.json) · [DB 초기 스키마](supabase/migrations/20261224000100_ppadeon.sql) · [배포 스크립트](deploy/firebase.ps1)

PowerShell에서 `.\deploy\firebase.ps1`을 실행하면 빌드와 로컬 테스트만 수행합니다. 클라우드 배포는 별도의 `-Deploy` 옵션으로 실행합니다.

</details>

## 팀 작업과 브랜치 선택

**최신 `main` → 작업 브랜치 → PR → 검토와 백업 → 병합 → 로컬 동기화**

1. **팀원**은 최신 `main`에서 새 브랜치를 만들고 작업 하나당 PR 하나를 엽니다.
2. **관리자**는 충돌 여부와 테스트 결과를 확인하고 병합 전후의 코드를 백업합니다.
3. **팀원**은 병합 후 `main`에서 `git pull --ff-only origin main`을 실행합니다. 다음 작업에는 새 브랜치를 사용합니다.

[브랜치별 역할과 병합 기록](docs/branches.md) · [팀 Git 명령어와 충돌 대응](docs/team-git.md) · [열린 PR](https://github.com/casper0217/ppadeon/pulls) · [전체 브랜치](https://github.com/casper0217/ppadeon/branches/all)

<details>
<summary><strong>작업 유형별 브랜치 이름</strong></summary>

| 작업 | 브랜치 | 사용 기준 |
| --- | --- | --- |
| 공통 기준 | `main` | 검토한 변경을 관리자가 병합합니다. 팀원은 여기서 최신 코드를 받습니다. |
| 기능 추가 | `feature/*` | 예시로 `feature/studio-calendar`를 사용합니다. 기존 `feat/*`도 기능 개발 이력입니다. |
| 오류 수정 · 구조 개선 | `fix/*` · `refactor/*` | 오류 재현과 수정은 `fix/`, 동작을 유지하는 구조 변경은 `refactor/`로 구분합니다. |
| 데이터 · 문서 · 환경 설정 | `data/*` · `docs/*` · `chore/*` | 각각 가상 데이터, 가이드, 도구·설정 변경에 사용합니다. |
| 통합 · 검증 | `integration/*` · `verify/*` | 여러 기능을 합쳐 보거나 특정 버전을 검증합니다. PR의 병합 대상도 확인합니다. |
| 복구 지점 | `backup/*` | 관리자가 병합 전후의 코드를 보관합니다. 추가 커밋이나 PR을 만들지 않습니다. |

</details>

> Git 병합으로 서버가 자동 배포되지는 않습니다. Git 백업에는 내부망 PostgreSQL 데이터, 원본 사진, 계정 보관 파일이 포함되지 않습니다. [QA 서버 백업 절차](docs/local-qa.md)를 별도로 따릅니다.

## 개발 문서

| 목적 | 문서 |
| :--- | :--- |
| 개발 환경 설정 | [웹 설치와 테스트](web/README.md) · [소셜 로그인 설정](web/README.md#제공사-앱-설정) · [시연 순서](web/README.md#시연-순서) |
| 서버 관리 | [공동 QA와 백업](docs/local-qa.md) · [PostgreSQL 이전](docs/postgresql.md) · [AWS 이전과 보안](docs/aws-transition.md) |
| 기획과 변경 이력 | [v2.3 점검](docs/web-v2.3.md) · [v2.2 기획서](docs/v2.2/기획서-v2.2.md) · [환경 점검](docs/v2.2/환경-점검.md) · [개발 프롬프트](docs/v2.2/개발-프롬프트.md) |

[↑ 맨 위로](#top)
