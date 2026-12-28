# 빠던 팀 Git 작업 순서

**기본 규칙**　작업 하나에 브랜치 하나와 PR 하나를 사용합니다. 각 개발자는 자신의 작업 브랜치에 푸시합니다. 리뷰 후 지정 담당자 한 명이 GitHub에서 `main`에 병합합니다. 팀원들이 같은 PR을 다시 병합할 필요는 없습니다.

## 팀원이 업데이트를 받는 방법

- **배포된 웹 사용**　팀 공지의 웹 주소로 접속합니다. 다른 PC에서 Git을 받을 필요가 없습니다.
- **개발 PC**　PR 병합 후 아래 최신화 절차를 실행합니다. 처음 한 번은 [웹 설치](../web/README.md#실행)가 필요합니다. 화면 변경 후에는 `web` 폴더에서 `npm run build`를 실행하고, 서버 코드 변경 후에는 로컬 서버를 재시작합니다.
- **데이터**　각 개발 PC의 로컬 SQLite와 사진 폴더는 독립적입니다. 배포된 웹에서 입력한 정보는 공용 Supabase에 저장됩니다. Git pull은 소스만 갱신하며 DB, 사진, 비밀키를 동기화하지 않습니다. 팀원은 배포용 설정 도구를 실행하지 않습니다.

## 1. 새 작업 시작

저장소 루트에서 `git status`를 먼저 확인합니다. 미완료 변경은 현재 작업 브랜치에서 커밋하거나 임시 보관한 뒤 이동합니다. 예시 브랜치와 파일 이름은 작업에 맞게 바꿉니다.

```bash
git switch main
git pull --ff-only origin main
git switch -c feature/studio-price-filter
```

## 2. 개발 중 다른 PR이 먼저 병합된 경우

진행 중인 작업을 현재 브랜치에 커밋해 둡니다. 아래 명령은 **현재 작업 브랜치에** 최신 공통 코드를 반영합니다. 새 작업을 시작할 때마다 이 단계를 중복 실행할 필요는 없습니다.

```bash
git branch --show-current
git fetch origin
git merge origin/main
```

충돌이 생기면 양쪽 변경을 검토하고 해결한 파일만 `git add`한 후 `git merge --continue`를 실행합니다. 진행 중인 병합을 취소하려면 `git merge --abort`를 사용합니다. 해결 후 다시 테스트합니다.

## 3. 검증과 푸시

웹은 저장소 루트의 PowerShell에서 `.\deploy\firebase.ps1`로 빌드와 API 테스트를 실행합니다. 브라우저 흐름은 `web` 폴더에서 `npm run test:e2e`로 확인합니다. 옷결은 [통합 점검표](integration.md)를 따릅니다.

```bash
git status
git add web/src/features/Discover.tsx
git diff --cached
git commit -m "feat: 스튜디오 가격 필터 추가"
git push -u origin feature/studio-price-filter
```

[GitHub PR 생성](https://github.com/casper0217/ppadeon/compare)에서 base는 `main`, compare는 내 브랜치로 선택합니다. 작업 범위, 테스트 결과, DB 변경 여부를 기록합니다. 리뷰 수정은 같은 브랜치에서 커밋하고 `git push`하면 됩니다. 고객 사진, DB 파일, 인증 키와 환경 파일은 올리지 않습니다.

## 4. 내 PR 병합 후

```bash
git switch main
git pull --ff-only origin main
```

다음 작업은 이 상태에서 새 브랜치를 만듭니다. `--ff-only`가 실패하면 작업을 덮어쓰지 말고 `git status`와 `git log --oneline --left-right main...origin/main`으로 차이를 확인합니다.

**배포는 별도 작업입니다.** GitHub 병합만으로 서버가 바뀌지 않습니다. 배포 담당자가 [배포 절차](deployment.md)에 따라 검증한 커밋을 배포하고 접속 주소와 커밋 번호를 팀에 공유합니다.
