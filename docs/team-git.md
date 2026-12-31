# 빠던 팀 개발 가이드

**브랜치를 고를 때** [작업 유형별 기준](development.md#팀-작업과-브랜치-선택)과 [실제 브랜치별 역할·병합 기록](branches.md)을 확인해. 이전 PR이 병합됐다면 같은 분야의 후속 작업도 최신 `main`에서 새 브랜치를 만들어 시작해.

> **공동 테스트**　[내부망 QA 가이드](local-qa.md)를 참고해. 팀원은 서버 담당자가 공유한 HTTPS 주소로 접속하면 돼. 코드만 Git에서 받고 DB, 사진 원본, 계정 파일, 인증서 개인 키는 올리지 않아. 팀 테스트 서버에는 로그인한 계정의 변경 사항이 저장돼.

[저장소](https://github.com/casper0217/ppadeon) · [열린 PR](https://github.com/casper0217/ppadeon/pulls) · [새 PR 만들기](https://github.com/casper0217/ppadeon/compare) · [백업 브랜치](https://github.com/casper0217/ppadeon/branches/all?query=backup%2F) · [운영 웹](https://seasac-86bb2.web.app) · [로컬 시연](http://127.0.0.1:8715/)

> **팀원은 작업 브랜치에 Push하고 PR을 등록하면 돼.** 관리자는 검토 후 병합 직전의 main을 백업하고, 병합과 배포를 따로 진행해. PR의 자동 병합은 켜지 않아.

| 지금 할 일 | 바로 가기 |
|---|---|
| 설치했으니 작업 시작 | 01 · 매일 쓰는 명령어 |
| 작업을 올리고 리뷰 요청 | 02 · PR 만드는 법과 양식 |
| 처음 참여하거나 테스트할 때 | 03 · 설치와 검증 |
| 담당 폴더, 충돌, 보안 확인 | 04 · 협업 규칙 |
| 관리자에게 병합 요청이 왔을 때 | 05 · 백업 → 병합 → 배포 |
| 단톡방 공지 및 AI에 작업 요청 | 06 · 공지 / 07 · 복사용 프롬프트 |

## 01 · 매일 쓰는 명령어

Windows PowerShell에서 저장소 루트(예시 `C:\ppaddeon\ppadeon`)를 열어. 아래 A, B, C 중 **지금 상황에 맞는 것 하나만** 실행해. 예시 브랜치와 파일은 본인 작업에 맞게 바꿔. 명령이 실패하면 다음 단계로 넘어가지 않아.

**먼저 상태 확인**

```powershell
git status -sb
git branch --show-current
```

변경 파일이 보이면 내 작업인지 확인해. 작업 중이던 브랜치에 필요한 파일만 커밋하거나 별도 보관한 뒤 이동해. 출처를 모르는 변경은 보존하고 담당자에게 확인해.

### A. 새 기능 시작

```powershell
git switch main
git pull --ff-only origin main
git switch -c feature/studio-price-filter
git branch --show-current
```

### B. 진행 중인 브랜치에 최신 main 반영

```powershell
git switch feature/studio-price-filter
git fetch origin
git merge origin/main
```

이 명령은 내 작업 브랜치에 공통 변경을 가져와. main에는 영향을 주지 않아. 다른 PC에서도 같은 브랜치를 수정했다면 먼저 해당 원격 작업 브랜치와 동기화해. 충돌이 나면 04로 이동해.

### C. 내 PR이 병합된 뒤 최신화

```powershell
git switch main
git pull --ff-only origin main
git log -1 --oneline
```

팀원이 같은 PR을 다시 병합할 필요는 없어. 새 작업은 새 브랜치에서 시작해. 화면 변경은 웹을 다시 빌드하고 서버 변경은 재시작해. Git은 개인 DB, 사진, 비밀번호를 동기화하지 않아.

### D. 작업을 마쳤을 때

03의 담당별 테스트 후 변경 내역을 확인해. 아래는 가격 필터 예시야.

```powershell
git status -sb
git diff
git add -- web/src/features/Discover.tsx
git diff --cached --stat
git diff --cached --check
git diff --cached
```

의도한 파일만 포함됐고 현재 브랜치가 본인 작업 브랜치일 때만 실행해.

```powershell
git commit -m "feat(web): 스튜디오 가격 필터 추가"
git push -u origin feature/studio-price-filter
```

같은 PR의 수정은 같은 브랜치에 추가 커밋하고 `git push`하면 돼. 이미 열린 PR에 자동으로 반영돼.

## 02 · PR 만드는 법과 양식

**PR(Pull Request)은 내 브랜치의 변경을 검토하고 main에 합쳐 달라는 요청이야.** 로컬에서 최신 코드를 받는 `git pull`과 구분해.

| 동작 | 결과 |
|---|---|
| Commit | 내 PC에 변경 이력 저장 |
| Push | GitHub의 작업 브랜치에 업로드 |
| Create pull request | 비교·리뷰 화면 생성. main 유지 |
| Approve | 검토자가 승인. 자동 병합을 설정하면 조건 충족 시 병합될 수 있음 |
| Merge pull request → Confirm merge | 관리자가 main에 변경 반영. 저장소 설정에 따라 Squash 등 버튼명이 다름 |
| Pull | 팀원 PC에 최신 코드 반영 |
| Deploy | 운영 사이트에 검증된 버전 반영 |

### GitHub에서 누르는 순서

1. [Pull requests](https://github.com/casper0217/ppadeon/pulls)에서 같은 브랜치의 열린 PR이 있는지 확인해. 있다면 그 PR에 추가해.
2. 없으면 **New pull request**를 눌러. Push 직후의 **Compare & pull request**로 시작해도 돼.
3. **base**는 `main`, **compare**는 본인 작업 브랜치로 지정해. [챗봇 브랜치 비교 예시](https://github.com/casper0217/ppadeon/compare/main...feature/chatbot-recovery-voice)
4. 커밋과 변경 파일 목록을 살펴봐. 관련 없는 화면이나 배포 설정까지 포함되면 이유를 설명하거나 분리해.
5. 제목과 아래 본문을 채우고 **Create pull request**를 눌러. 미완성이라면 Draft로 올려.
6. 관리자에게 PR 링크와 마지막 커밋을 보내. **Merge, Enable auto-merge는 누르지 않아.**

### PR 본문 복사

```text
## 목적
- 해결할 문제 / 사용자가 확인할 변화

## 범위
- 작업 브랜치 / 검토 대상 커밋
- 변경 폴더 / 공통 파일을 수정한 이유

## 확인 결과
- 실행한 명령과 실제 결과
- 화면 재현 순서 / 기대 결과 / 개인정보를 가린 전후 화면
- 미검증 항목과 이유

## 운영 영향 (없으면 '없음')
- SQL 파일명과 순서 / 기존 데이터 호환 / 되돌리는 방법
- API 요청·응답 / 권한 / 환경변수 이름만
- 패키지·모델·외부 서비스 / 비용 / 외부로 전송되는 정보

## 검토 요청
- 다른 담당자가 확인할 사항 / 배포 후 확인 방법
```

## 03 · 설치와 검증

### 최초 1회

이미 저장소가 있다면 복제를 건너뛰어. 이름과 이메일은 본인 값으로 바꿔. 공개 저장소에서는 GitHub의 비공개 커밋 이메일을 권장해.

```powershell
git clone https://github.com/casper0217/ppadeon.git
cd ppadeon
git config user.name "본인 이름"
git config user.email "본인 GitHub 커밋 이메일"
git status -sb
```

### 웹 · Windows / Python 3.13 / Node.js 24 / npm

```powershell
cd web
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd ci
npm.cmd run build
.\run-demo.cmd
```

[로컬 시연](http://127.0.0.1:8715/)에서 브랜드·스튜디오·관리자 시연 계정을 사용해. 종료는 Ctrl+C. 내부망 테스트는 시연 서버를 먼저 종료하고 루트에서 `.\run-ppadeon-lan.cmd`를 실행해. 두 모드 모두 8715를 사용해. 내부망에는 테스트 데이터만 입력해.

**푸시 전 웹 검증** · 새 PowerShell을 저장소 루트에서 열어. 브라우저 테스트에는 Edge가 필요해.

```powershell
cd web
.\.venv\Scripts\python.exe -m pytest -q
npm.cmd run build
npm.cmd run test:e2e
```

의존성 파일이 바뀌면 해당 설치 명령을 다시 실행해. 주요 사용자 흐름은 브랜드 의뢰(일정·견적) → 스튜디오 연결 → 샘플 테스트·승인 → 본 촬영 → 검수·수정 → 납품 순으로 변경된 구간과 앞뒤 단계를 확인해.

### 옷결 · Windows x64 / Python 3.12

웹과 별도 가상환경을 써. 아래 `D:\Otgyeol4\app`은 승인된 모델과 예시 자료가 있는 실제 경로로 바꿔. 모델이 없으면 담당자에게 요청해.

```powershell
cd otgyeol
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe install_assets.py D:\Otgyeol4\app
.\.venv\Scripts\python.exe check_runtime.py
.\.venv\Scripts\python.exe app/start.py
```

푸시 전 `check_runtime.py`를 다시 실행하고 원본 보존, 원본 해상도 저장, 의류 색상·경계선, 세부 컷 유지, 일괄 처리, GPU 속도·메모리를 확인해. Photoshop 사용 여부와 미검증 장비를 기록해.

### 촬영 에이전트 · 웹 가상환경

저장소 루트에서 아래 테스트를 실행해. 실제 촬영 자료 대신 사용 허가된 샘플로 컷 연결, 사진 검사, 실패 시 재시도를 확인해.

```powershell
.\web\.venv\Scripts\python.exe -m pytest -q web/tests/test_local_delivery.py web/tests/test_photo_check.py
```

## 04 · 협업 규칙

### 담당 범위

| 영역 | 경로 | 변경 전 확인 |
|---|---|---|
| 웹 화면 | `web/src/` | React·TypeScript, 공통 화면과 라우팅 |
| API·인증 | `web/backend/`, `web/server.py` | FastAPI, 세션·권한·응답 호환 |
| DB | `supabase/migrations/` | 신규 SQL 파일, 기존 데이터·로컬 SQLite 호환 |
| 옷결 | `otgyeol/app/` | OpenCV·Pillow·ONNX Runtime·DirectML |
| 촬영 연동 | `agent/` | 납품·사진 검사. 테더와 분류는 구현 범위를 별도 확인 |
| 공통 규격 | `docs/work-order-api.md` | 양쪽 담당자 합의. `shared/`는 제안 경로 |
| 문서·배포 | `docs/`, `deploy/`, `firebase.json` | 운영 설정은 배포 담당자와 협의 |

담당 밖 파일을 바꿔야 하면 이유와 영향을 먼저 공유해. 라이브러리 전체 업데이트는 피하고 새 패키지는 호환성·라이선스·비용을 확인해. 의존성 명세와 잠금 파일을 함께 관리해.

### 브랜치와 커밋

- 작업 하나에 브랜치 하나, PR 하나를 사용해. 기능은 `feature/web-login`, 수정은 `fix/image-upload`, 문서는 `docs/architecture`, 통합 시험은 `integration/v2.5`처럼 작성해.
- `main`은 검토 완료 코드, `backup/*`은 보존용이야. 백업 브랜치에 신규 작업, 추가 푸시, PR 생성, 삭제를 하지 않아.
- 커밋은 `유형(영역): 구체적인 변경`으로 작성해. 예시는 `fix(otgyeol): 흰색 소매 경계 손실 수정`이야.
- 유형은 `feat` 기능, `fix` 오류, `refactor` 구조, `style` 형식, `design` 화면, `docs` 문서, `test` 테스트, `perf` 성능, `chore` 환경·유지보수로 구분해.

### 충돌과 실수 대응

1. `git status`와 `git diff --name-only --diff-filter=U`로 충돌 파일을 확인해.
2. 양쪽 담당자의 변경을 비교해. 한쪽 파일 전체로 덮어쓰지 않아.
3. 합의한 수정 후 충돌 표시를 제거하고 해결한 파일만 `git add -- 파일경로`로 추가해.
4. `git diff --cached --check`와 관련 테스트를 실행해. 진행 중인 merge라면 `git merge --continue`로 마치고 작업 브랜치에 푸시해.
5. 해결이 어렵다면 진행 중인 merge에 한해 `git merge --abort`로 취소하거나 담당자에게 상황을 전달해. 병합 시작 전부터 변경이 있었다면 먼저 별도 보존해.
6. `pull --ff-only`가 실패하면 `git log --oneline --left-right main...origin/main`으로 차이를 확인해. 강제 초기화하지 않아.

**금지** · main 직접 푸시, 강제 푸시, 무단 `reset --hard`, `clean -fd`, `restore .`, `branch -D`. `git add .` 대신 파일을 지정해.

**Git·단톡방·AI 입력에서 제외** · 실제 .env, 관리자 암호, OAuth·API 키, DB 파일과 백업, 개인정보, 원본 사진·PSD, 비공개 로그, 모델 가중치. 가상환경, node_modules, dist, build24, 실행 패키지도 커밋하지 않아. 예시 설정에는 변수명만 기록해. 비밀값이 노출되면 공유를 중단하고 관리자에게 즉시 알려 폐기·교체해.

## 05 · 관리자 전용 — 병합 전 백업과 배포

> **순서** · PR 검토 → 현재 원격 main 백업 및 대조 → GitHub 병합 → 로컬 최신화 → 테스트 → 필요한 DB 변경과 배포 → 운영 검증. 백업 기준은 PR을 합치기 직전의 원격 main이야.

### 1. 병합하기 전에

- PR의 마지막 커밋과 테스트한 커밋이 같은지 확인해. 최신 main과의 차이, 공통 파일, SQL, 환경변수, 비용, 변경 후 복구 방법을 검토해.
- **PR마다 새 백업**을 남겨. 아래 블록은 저장소 루트의 PowerShell에서 관리자만 실행해. 로컬 작업 브랜치를 전환하지 않고 GitHub에 새 백업 브랜치 한 개를 만들어. 기존 이름이 있으면 중단해.

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $pr = Read-Host 'PR number (digits only)'
    if ($pr -notmatch '^[1-9][0-9]*$') { throw 'Invalid PR number' }
    $url = git remote get-url --push origin
    if ($LASTEXITCODE -ne 0 -or $url -notmatch '^(https://github\.com/|git@github\.com:)casper0217/ppadeon(\.git)?$') { throw 'Check origin' }
    git fetch origin main
    if ($LASTEXITCODE -ne 0) { throw 'Fetch failed' }
    $sha = git rev-parse --verify 'FETCH_HEAD^{commit}'
    if ($LASTEXITCODE -ne 0) { throw 'Missing origin/main' }
    $name = "backup/main-$(Get-Date -Format yyyyMMdd-HHmmss)-pr$pr-$($sha.Substring(0,7))"
    $ref = "refs/heads/$name"
    $exists = git ls-remote --heads origin $ref
    if ($LASTEXITCODE -ne 0 -or $exists) { throw 'Check backup name and remote' }
    git push origin "${sha}:$ref"
    if ($LASTEXITCODE -ne 0) { throw 'Backup failed. Do not merge.' }
    $rows = @(git ls-remote --heads origin refs/heads/main $ref)
    if ($LASTEXITCODE -ne 0 -or $rows.Count -ne 2 -or
        $rows -notcontains "$sha$([char]9)$ref" -or
        $rows -notcontains "$sha$([char]9)refs/heads/main") {
        throw 'Verification failed or main changed. Do not merge.'
    }
    Write-Host "BACKUP VERIFIED  $name  $sha"
}
```

**`BACKUP VERIFIED`가 출력될 때만** 브랜치명과 전체 SHA를 PR에 남겨. 도중에 main이 바뀌면 새 기준으로 재검토하고 다시 백업해. 백업 직후 GitHub가 제안하는 Compare & pull request는 무시해. 백업은 작업 중인 파일, 운영 DB, 업로드 사진, 비밀값을 포함하지 않아.

### 2. 병합하고 로컬 최신화

GitHub에서 검토한 기능 PR의 대상이 main인지 다시 확인하고 **Merge pull request → Confirm merge**를 진행해. 로컬에서 `git status -sb`를 확인하고 미커밋 변경이 있으면 먼저 보존해. 깨끗한 상태에서만 아래를 실행해.

```powershell
git switch main
git pull --ff-only origin main
git status -sb
git log -1 --oneline
```

병합 결과와 배포할 커밋이 같은지 확인해. 다른 팀원은 01의 C를 실행하고, 별도 작업 중이라면 B를 사용해.

### 3. 배포 전 검증과 운영 반영

운영 환경은 Firebase Hosting(웹), Cloud Run(API), Supabase PostgreSQL과 비공개 Storage를 사용해. 운영 관리자 계정은 [관리자 화면](https://seasac-86bb2.web.app/admin) 전용이며 개발팀에 공유하지 않아.

1. 현재 Firebase 라이브 릴리스 ID와 이전 정상 버전, Cloud Run 트래픽 리비전과 비율을 기록해. 과거 공지의 ID를 그대로 재사용하지 않아.
2. DB 변경이 있다면 실제 운영 스키마와 비교해. 별도 환경에서 검증하고 DB 백업과 복원 가능 여부를 확인해. 사진 변경은 Storage도 따로 보호해.
3. 배포 PC에서 아래 사전 점검을 실행해. 이 단계는 운영에 배포하지 않아.

```powershell
.\deploy\firebase.ps1 -CheckCloud
```

4. 승인된 변경 순서에 따라 운영 담당자만 SQL을 적용하고 결과를 검증해. 기존 API와 호환되는 추가 변경은 새 API보다 먼저 적용할 수 있어. 삭제나 컬럼명 변경은 구버전 호환 계획이 없으면 보류해. **배포 스크립트는 SQL을 자동 적용하지 않아.**
5. 승인과 준비가 끝나면 아래 명령만 별도로 실행해. Cloud Run → Firebase 순서로 반영되므로 중간에 실패하면 양쪽 버전을 각각 확인해.

```powershell
.\deploy\firebase.ps1 -Deploy
```

6. `Verified Hosting and API` 출력 후 [운영 웹](https://seasac-86bb2.web.app)과 [API 상태](https://seasac-86bb2.web.app/api/health), 로그인, 변경 기능을 확인해. PR 번호·커밋·검증 결과를 팀에 공유해.
7. 장애 시 추가 배포를 멈춰. 호환되는 이전 Firebase 릴리스와 Cloud Run 리비전으로 복구하고 재검증해. **코드 롤백으로 DB나 사진은 복구되지 않아.** 데이터 복구는 영향과 손실 범위 확인 후 따로 진행해.

**GitHub 보호 설정 권장안** · [Rulesets](https://github.com/casper0217/ppadeon/settings/rules)에서 main에 PR 필수, 승인 1명, 새 커밋 후 이전 승인 무효화, 대화 해결 필수, 강제 푸시·삭제 차단을 검토해. 관리자 본인의 PR에도 별도 검토자가 필요해. CI가 안정화된 후 필수 검사를 연결해. backup/*는 수정·삭제 제한을 별도로 검토해. 실제 적용 여부는 저장소 설정에서 확인해.

[웹 설치](https://github.com/casper0217/ppadeon/blob/main/web/README.md) · [통합 점검](https://github.com/casper0217/ppadeon/blob/main/docs/integration.md) · [배포 절차](https://github.com/casper0217/ppadeon/blob/main/docs/deployment.md) · [DB 절차](https://github.com/casper0217/ppadeon/blob/main/docs/postgresql.md) · [GitHub PR 안내](https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/proposing-changes-to-your-work-with-pull-requests/creating-a-pull-request) · [GitHub 보호 규칙](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets)

## 06 · 팀 단톡방 공지

```text
[빠던 개발팀 공지]
저장소 https://github.com/casper0217/ppadeon
PR 목록 https://github.com/casper0217/ppadeon/pulls

① 작업 시작 전 git status 확인 → 최신 main에서 기능 브랜치 생성
② 진행 중인 브랜치에는 git fetch origin 후 git merge origin/main
③ 담당 파일만 수정하고 테스트 → 작업 브랜치에 Push
④ GitHub에서 base main / compare 내 브랜치로 PR 생성
⑤ PR 링크, 커밋, 테스트 결과, SQL·API·비용 변경 여부 공유

PR 생성은 검토 요청입니다. 자동 병합을 켜지 마세요.
관리자가 병합 전 main 백업, 최종 병합, 운영 DB 변경과 배포를 담당합니다.
충돌 시 강제 초기화하지 말고 관련 담당자에게 알려 주세요.
운영 비밀번호·키·고객 자료는 Git, 채팅, AI 입력에 올리지 마세요.
```

## 07 · AI 코딩 도구에 전달할 프롬프트

**팀원은 A를 복사하고 대괄호만 채워.** 관리자가 통합을 검토할 때는 B를 사용해. 두 프롬프트 모두 운영 변경은 기본적으로 보류해.

### A. 팀원용 — 개발부터 PR 준비까지

```text
저장소: https://github.com/casper0217/ppadeon
담당 영역: [웹 / 백엔드 / 챗봇 / 옷결 / 촬영 에이전트 / 문서]
목표: [누가 어떤 상황에서 무엇을 할 수 있어야 하는지]
완료 기준: [정상 동작, 오류 처리, 유지해야 하는 기존 동작]
수정 허용 범위: [폴더·파일]
브랜치: [기존 작업 브랜치 또는 새 브랜치 이름]
허용 작업: [기본은 로컬 수정·테스트·PR 초안만. 커밋, Push, PR 생성은 각각 명시]

빠던은 브랜드 의뢰 → 견적·일정 확정 → 스튜디오 연결 → 샘플 승인 → 본 촬영 → 검수 → 납품을 지원한다.
웹은 web/src의 React·TypeScript, web/backend의 FastAPI, Python 3.13과 Node 24를 사용한다.
공동 QA는 PostgreSQL과 로컬 파일을 사용한다. 독립 시연에만 SQLite를 사용한다. 클라우드 배포는 별도 요청 시 진행한다.
옷결은 otgyeol의 별도 Python 3.12 환경을 사용한다. agent/는 사진 검사와 납품을 담당한다.

1. 관련 지침과 실제 코드를 읽고 git status -sb, 현재 브랜치, 원격 main과의 차이를 확인한다.
2. main과 backup/*에서 개발하지 않는다. 미커밋 변경은 보존한다. 작업 트리가 깨끗하면 새 작업은 최신 origin/main에서 별도 브랜치를 만든다. 기존 작업은 같은 브랜치를 사용한다. 충돌이나 타인 변경이 있으면 덮어쓰지 않는다.
3. 허용 범위 안에서 구현한다. 공통 규격, DB, API, 인증, 비용, 외부 전송 또는 담당 밖 변경은 영향과 대안을 먼저 설명하고 합의 후 진행한다.
4. 운영 비밀번호, DB 연결 문자열, .env 내용, 고객 사진, 모델 파일을 읽어 출력하거나 커밋하지 않는다. 운영 DB에 접속하거나 SQL을 적용하지 않는다. 신규 SQL이 필요하면 검토용 파일과 적용·복구 계획을 작성한다.
5. 웹은 web/에서 가상환경 Python으로 pytest -q, npm.cmd run build, 관련 화면의 npm.cmd run test:e2e를 수행한다. 옷결은 별도 가상환경의 check_runtime.py와 샘플 검증을 수행한다. 에이전트는 로컬 사진 검사·납품 테스트를 수행한다.
6. git diff와 git status를 재확인한다. 명시적으로 허용된 경우에만 본인 작업 파일을 커밋하고 해당 작업 브랜치로 Push하거나 base main으로 PR을 생성한다. 기존 PR이 있으면 중복 생성하지 않는다.
7. 강제 초기화, 강제 Push, main 병합, 자동 병합, 백업 브랜치 변경, 운영 배포는 금지한다.

최종 보고: 브랜치와 커밋, 변경 파일과 이유, 실행 명령과 결과, 미검증 항목, DB·API·비용 영향, 남은 위험, PR 링크 또는 복사 가능한 PR 초안.
```

### B. 관리자용 — 병합 전 검토만

```text
빠던 저장소 casper0217/ppadeon의 PR [번호 또는 URL]을 검토해.
기대하는 커밋은 [SHA 또는 미지정]이야. 이번 요청은 읽기 전용이야.

1. 실제 원격 main과 PR의 최신 커밋을 비교해. 제출자가 말한 후보와 다르면 구분해서 보고해.
2. 충돌 가능성, 담당 밖 변경, 누락된 기능, 테스트 근거, 추가 환경변수 이름, 유료 서비스와 외부 데이터 전송을 검토해.
3. SQL별 대상 테이블·컬럼, 기존 API 호환성, 적용 순서, 데이터 복구 방법을 정리해. 운영 조회 권한이 없다면 미확인으로 남겨.
4. 병합 직전 원격 main의 SHA를 기준으로 새 backup/* 이름과 검증 계획을 제시해. 기존 백업을 덮어쓰지 않아. 백업 실행은 별도 승인까지 보류해.
5. 배포 전 Firebase 라이브 릴리스, Cloud Run 트래픽 대상과 이전 정상 버전, DB·Storage 백업 여부를 확인할 항목으로 분리해. 과거 ID를 현재 값으로 단정하지 마.
6. 결론은 병합 가능 / 수정 후 재검토 / 보류 중 하나로 제시해. 근거와 파일 위치, 다음 담당자, 검증 방법을 적어.

코드 수정, GitHub Push, PR 병합, SQL 적용, 배포, 롤백은 실행하지 마. 비밀값은 출력하지 마.
```
