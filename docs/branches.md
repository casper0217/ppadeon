# 빠던 브랜치별 역할

[README로 돌아가기](../README.md) · [작업 순서와 PR 양식](team-git.md) · [GitHub 브랜치](https://github.com/casper0217/ppadeon/branches/all) · [열린 PR](https://github.com/casper0217/ppadeon/pulls)

**새 작업은 [`main`](https://github.com/casper0217/ppadeon/tree/main)에서 시작해.** 아래 이름은 이전 작업을 찾을 때 사용해. 진행 중인 PR을 이어서 수정할 때는 그 PR의 작업 브랜치에 푸시해.

| 지금 하려는 일 | 확인할 곳 |
| --- | --- |
| 새 기능을 만들거나 오류를 고치기 | [브랜치 선택 기준](development.md#팀-작업과-브랜치-선택)과 [팀 Git 가이드](team-git.md) |
| 이미 병합된 작업의 변경 내용 확인 | 아래 분야별 표에서 브랜치 이름 또는 PR 번호 선택 |
| PR은 병합됐는데 main에 코드가 보이지 않을 때 | [별도 검토할 작업 브랜치](#별도-검토할-작업-브랜치)에서 병합 대상 확인 |
| 이전 버전의 코드 확인 | [병합 기록 백업](#병합-기록-백업) 또는 [기능과 환경별 백업](#기능과-환경별-백업) |
| QA 서버의 회원·사진 데이터 복구 | [로컬 QA 백업과 복원](local-qa.md) |

## 확인 기준

2026-12-29 원격 [`main`의 `e26a000`](https://github.com/casper0217/ppadeon/commit/e26a00008cc8ed04ab4bcd6c93e084f874cb9a41) 기준으로 총 68개를 확인했어. 공통 기준인 `main` 1개, 작업·검증용 39개, 백업 28개야. 이 목록은 확인 시점의 기록이야. 최신 상태는 GitHub에서 확인해.

- **반영된 작업 36개**는 아래 웹 화면부터 인프라까지 다섯 표에 정리했어. 각 브랜치의 마지막 커밋이 당시 `main`의 이력에 포함돼 있어. 이후 기능이 바뀌었을 수 있어.
- **별도 검토 3개**는 마지막 커밋이 `main` 이력에 없어. 같은 변경이 다른 커밋으로 반영됐을 수 있으니 전체 브랜치를 다시 병합하기 전에 변경 파일을 비교해.
- **백업 28개**는 당시 코드를 확인할 때 사용해. 브랜치 이름 끝의 숫자만 믿지 말고 실제 커밋을 확인해. PR 열의 ‘—’는 이 표에서 연결한 PR이 없다는 뜻이야.

> **키즈 스튜디오 예시**　[#31](https://github.com/casper0217/ppadeon/pull/31)은 데모용 스튜디오 6곳과 사진 30장을 추가했어. 서버 PC의 `feature/local-qa-kids`는 기존 40곳을 유지하면서 키즈 계정 6곳과 원본을 내부망 PostgreSQL에 연결하는 작업이야. 확인 당시 로컬 전용이라 원격 68개에서 제외했어. 코드를 받아도 DB가 자동으로 갱신되지는 않아.

## 웹 화면과 회원 관리

| 브랜치 | 작업 내용 | 관련 PR |
| --- | --- | --- |
| [`feature/web-ui-design`](https://github.com/casper0217/ppadeon/tree/feature/web-ui-design) | 홈 화면 테마, 자동 배너, 카테고리 탐색 | [#12](https://github.com/casper0217/ppadeon/pull/12) |
| [`feature/web-categories`](https://github.com/casper0217/ppadeon/tree/feature/web-categories) | 의류 분야별 스튜디오 목록과 촬영 예시 연결 | [#14](https://github.com/casper0217/ppadeon/pull/14) |
| [`feature/web-magazine-preview`](https://github.com/casper0217/ppadeon/tree/feature/web-magazine-preview) | 매거진형 홈, 렌즈 효과와 색감 비교 | [#20](https://github.com/casper0217/ppadeon/pull/20) |
| [`feature/web-fashion-groups`](https://github.com/casper0217/ppadeon/tree/feature/web-fashion-groups) | 패션 5개 분야와 남녀 촬영 예시 구분 | [#24](https://github.com/casper0217/ppadeon/pull/24) |
| [`feature/web-shooting-guide`](https://github.com/casper0217/ppadeon/tree/feature/web-shooting-guide) | 브랜드·스튜디오별 이용 가이드와 준비 목록 | [#27](https://github.com/casper0217/ppadeon/pull/27) |
| [`feature/studio-onboarding`](https://github.com/casper0217/ppadeon/tree/feature/studio-onboarding) | 입점 활동명, 촬영 단가, 소개, 포트폴리오 등록 | [#8](https://github.com/casper0217/ppadeon/pull/8) |
| [`feature/studio-page`](https://github.com/casper0217/ppadeon/tree/feature/studio-page) | 스튜디오 상세 페이지, 상품별 의뢰서와 모의 견적 | [#25](https://github.com/casper0217/ppadeon/pull/25) |
| [`feature/admin-operations`](https://github.com/casper0217/ppadeon/tree/feature/admin-operations) | 관리자 회원 통계, 입점 심사, 공개 상태 관리 | — |
| [`feature/member-studios-only`](https://github.com/casper0217/ppadeon/tree/feature/member-studios-only) | 승인된 회원 스튜디오 중심으로 탐색 화면 개편 | — |

## 촬영 자료와 QA 계정

| 브랜치 | 작업 내용 | 관련 PR |
| --- | --- | --- |
| [`data/studios-2026-12-28-v2`](https://github.com/casper0217/ppadeon/tree/data/studios-2026-12-28-v2) | 가상 스튜디오 40곳의 기초 데이터와 검증 도구 | [#16](https://github.com/casper0217/ppadeon/pull/16) |
| [`feature/studio-photos`](https://github.com/casper0217/ppadeon/tree/feature/studio-photos) | 40곳의 포트폴리오 사진 200장 교체 | [#28](https://github.com/casper0217/ppadeon/pull/28) |
| [`feature/guide-portfolio-photos`](https://github.com/casper0217/ppadeon/tree/feature/guide-portfolio-photos) | 홈, 촬영 가이드, 챗봇이 회원 포트폴리오 사진을 사용하도록 변경 | — |
| [`feature/kids-studios`](https://github.com/casper0217/ppadeon/tree/feature/kids-studios) | 키즈 가상 스튜디오 6곳과 WebP 사진 30장 추가 | [#31](https://github.com/casper0217/ppadeon/pull/31) |
| [`feature/qa-studio-links`](https://github.com/casper0217/ppadeon/tree/feature/qa-studio-links) | QA 회원, 포트폴리오, 프로젝트 이력 연결 및 테스트 거래 분리 | — |

## 챗봇과 레퍼런스 검색

| 브랜치 | 작업 내용 | 관련 PR |
| --- | --- | --- |
| [`feature/chatbot-recovery-voice`](https://github.com/casper0217/ppadeon/tree/feature/chatbot-recovery-voice) | 챗봇 변경 사항을 팀 웹 코드와 합쳐 사전 검증 | — |
| [`verify/chatbot-team-601937f`](https://github.com/casper0217/ppadeon/tree/verify/chatbot-team-601937f) | 챗봇과 대화 복구 기능의 통합 후보 검증 | [#13](https://github.com/casper0217/ppadeon/pull/13) |
| [`feature/chatbot-recovery-followup`](https://github.com/casper0217/ppadeon/tree/feature/chatbot-recovery-followup) | 응답 유실 후 대화 복구와 여러 탭의 안내 동기화 | [#17](https://github.com/casper0217/ppadeon/pull/17) |
| [`fix/chatbot-retry-after-reopen`](https://github.com/casper0217/ppadeon/tree/fix/chatbot-retry-after-reopen) | 챗봇을 다시 열었을 때 실패한 요청 재시도 | [#18](https://github.com/casper0217/ppadeon/pull/18) |
| [`fix/pr17-chat-recovery-demo-ids`](https://github.com/casper0217/ppadeon/tree/fix/pr17-chat-recovery-demo-ids) | 재시도 처리, 여러 탭 복구 테스트, 시연 계정 번호 정리 | [#19](https://github.com/casper0217/ppadeon/pull/19) |
| [`fix/chatbot-bubble-layout`](https://github.com/casper0217/ppadeon/tree/fix/chatbot-bubble-layout) | 답변 말풍선 여백 수정 | [#21](https://github.com/casper0217/ppadeon/pull/21) |
| [`feature/chatbot-shoot-categories`](https://github.com/casper0217/ppadeon/tree/feature/chatbot-shoot-categories) | 촬영 분야 선택과 스튜디오 탐색 필터 연결 | [#26](https://github.com/casper0217/ppadeon/pull/26) |
| [`fix/chatbot-studio-recommendations-qa`](https://github.com/casper0217/ppadeon/tree/fix/chatbot-studio-recommendations-qa) | 요청 분야에 해당하는 스튜디오가 없을 때 대체 추천 | [#30](https://github.com/casper0217/ppadeon/pull/30) |
| [`feat/chatbot-serpapi-pinterest`](https://github.com/casper0217/ppadeon/tree/feat/chatbot-serpapi-pinterest) | SerpApi를 이용한 Pinterest 촬영 레퍼런스 검색 | [#33](https://github.com/casper0217/ppadeon/pull/33) |

## 촬영 에이전트와 납품

| 브랜치 | 작업 내용 | 관련 PR |
| --- | --- | --- |
| [`integration/web-otgyeol-v2.4`](https://github.com/casper0217/ppadeon/tree/integration/web-otgyeol-v2.4) | 빠던 웹과 옷결 4.0 편집기를 한 저장소에 통합 | — |
| [`feature/photo-validation`](https://github.com/casper0217/ppadeon/tree/feature/photo-validation) | 로컬 사진 폴더의 파일 형식·크기·해상도 검사 | [#1](https://github.com/casper0217/ppadeon/pull/1) |
| [`feature/local-photo-delivery`](https://github.com/casper0217/ppadeon/tree/feature/local-photo-delivery) | 로컬 촬영 파일을 웹 프로젝트에 제출하는 명령 | [#3](https://github.com/casper0217/ppadeon/pull/3) |
| [`feature/api-workorder`](https://github.com/casper0217/ppadeon/tree/feature/api-workorder) | 작업지시서 조회와 JSON 다운로드 API | [#4](https://github.com/casper0217/ppadeon/pull/4) |
| [`feature/approved-delivery-zip`](https://github.com/casper0217/ppadeon/tree/feature/approved-delivery-zip) | 최종 승인본 ZIP 생성 및 다운로드 API | [#2](https://github.com/casper0217/ppadeon/pull/2) |
| [`feature/web-approved-zip`](https://github.com/casper0217/ppadeon/tree/feature/web-approved-zip) | 완료 화면에서 승인본 ZIP 다운로드 | [#5](https://github.com/casper0217/ppadeon/pull/5) |
| [`feature/web-review-subscription`](https://github.com/casper0217/ppadeon/tree/feature/web-review-subscription) | 검수 화면에 구독 상태 반영 | [#6](https://github.com/casper0217/ppadeon/pull/6) |
| [`feature/web-delivery-file-feedback`](https://github.com/casper0217/ppadeon/tree/feature/web-delivery-file-feedback) | 납품 오류를 촬영 컷별로 표시 | [#7](https://github.com/casper0217/ppadeon/pull/7) |
| [`fix/storage-zip-read-cleanup`](https://github.com/casper0217/ppadeon/tree/fix/storage-zip-read-cleanup) | 사진 읽기 메모리 정리와 ZIP 다운로드 취소 테스트 | [#22](https://github.com/casper0217/ppadeon/pull/22) |

## 인프라와 문서

| 브랜치 | 작업 내용 | 관련 PR |
| --- | --- | --- |
| [`feature/firebase-supabase`](https://github.com/casper0217/ppadeon/tree/feature/firebase-supabase) | Firebase Hosting, Cloud Run, Supabase 연동 | — |
| [`feature/aws-portable-storage`](https://github.com/casper0217/ppadeon/tree/feature/aws-portable-storage) | 로컬 QA에서 RDS·S3로 이전할 준비와 소셜 로그인 설정 | [#29](https://github.com/casper0217/ppadeon/pull/29) |
| [`chore/deploy-preflight`](https://github.com/casper0217/ppadeon/tree/chore/deploy-preflight) | 배포 전 연결 설정과 인증서 확인 | [#11](https://github.com/casper0217/ppadeon/pull/11) |
| [`docs/platform-overview`](https://github.com/casper0217/ppadeon/tree/docs/platform-overview) | 서비스 소개, 촬영 흐름, PostgreSQL 전환 계획 | — |

## 별도 검토할 작업 브랜치

PR에서 `base`는 코드를 받는 브랜치이고 `head`는 작업한 브랜치야. [#10](https://github.com/casper0217/ppadeon/pull/10)은 작업 브랜치끼리 병합된 사례야. [현재 차이 보기](https://github.com/casper0217/ppadeon/compare/main...feature/otgyeol-work-order)

| 브랜치 | 작업 내용 | 관련 PR |
| --- | --- | --- |
| [`feature/otgyeol-work-order`](https://github.com/casper0217/ppadeon/tree/feature/otgyeol-work-order) | 옷결에서 작업지시와 승인 샘플 열기. #9 병합 뒤 #10을 이 브랜치에서 받음 | [#9](https://github.com/casper0217/ppadeon/pull/9) |
| [`feature/ppadeon-web-delivery`](https://github.com/casper0217/ppadeon/tree/feature/ppadeon-web-delivery) | 챗봇, 납품 검증과 장애 진단. #10의 병합 대상은 `feature/otgyeol-work-order` | [#10](https://github.com/casper0217/ppadeon/pull/10) |
| [`refactor/otgyeol-agent-layout`](https://github.com/casper0217/ppadeon/tree/refactor/otgyeol-agent-layout) | 옷결 촬영 에이전트와 이미지 편집 모듈 분리 | — |

## 병합 기록 백업

백업 브랜치에 새 커밋을 올리거나 PR을 열지 않아. 복구가 필요하면 관리자가 백업과 현재 `main`을 비교한 뒤 별도 작업 브랜치에서 필요한 변경을 검토해.

| 브랜치 | 보관한 시점과 내용 | 관련 PR |
| --- | --- | --- |
| [`backup/main-20261228-f16dc21`](https://github.com/casper0217/ppadeon/tree/backup/main-20261228-f16dc21) | 배포 사전 점검 이후 | [#11](https://github.com/casper0217/ppadeon/pull/11) |
| [`backup/main-pr13-333c3a9`](https://github.com/casper0217/ppadeon/tree/backup/main-pr13-333c3a9) | 챗봇 통합 | [#13](https://github.com/casper0217/ppadeon/pull/13) |
| [`backup/main-pr14-bb9bc73`](https://github.com/casper0217/ppadeon/tree/backup/main-pr14-bb9bc73) | 촬영 분류와 탐색 | [#14](https://github.com/casper0217/ppadeon/pull/14) |
| [`backup/main-pr16-b9f2c0a`](https://github.com/casper0217/ppadeon/tree/backup/main-pr16-b9f2c0a) | 스튜디오 기초 데이터 | [#16](https://github.com/casper0217/ppadeon/pull/16) |
| [`backup/main-pr17-d3313cc`](https://github.com/casper0217/ppadeon/tree/backup/main-pr17-d3313cc) | 챗봇 응답 복구 | [#17](https://github.com/casper0217/ppadeon/pull/17) |
| [`backup/main-pr18-15c290f`](https://github.com/casper0217/ppadeon/tree/backup/main-pr18-15c290f) | 챗봇 재시도 | [#18](https://github.com/casper0217/ppadeon/pull/18) |
| [`backup/main-pr19-6123bc6`](https://github.com/casper0217/ppadeon/tree/backup/main-pr19-6123bc6) | 재시도와 시연 계정 정리 | [#19](https://github.com/casper0217/ppadeon/pull/19) |
| [`backup/main-pr20-80f6ea9`](https://github.com/casper0217/ppadeon/tree/backup/main-pr20-80f6ea9) | 매거진형 홈 | [#20](https://github.com/casper0217/ppadeon/pull/20) |
| [`backup/main-pr24-cf8e5ca`](https://github.com/casper0217/ppadeon/tree/backup/main-pr24-cf8e5ca) | 패션 카테고리 | [#24](https://github.com/casper0217/ppadeon/pull/24) |
| [`backup/main-pr25-b3018e0`](https://github.com/casper0217/ppadeon/tree/backup/main-pr25-b3018e0) | 스튜디오 페이지 | [#25](https://github.com/casper0217/ppadeon/pull/25) |
| [`backup/main-pr26-56868cf`](https://github.com/casper0217/ppadeon/tree/backup/main-pr26-56868cf) | 챗봇 카테고리 | [#26](https://github.com/casper0217/ppadeon/pull/26) |
| [`backup/main-pr27-6448503`](https://github.com/casper0217/ppadeon/tree/backup/main-pr27-6448503) | 이용 가이드 | [#27](https://github.com/casper0217/ppadeon/pull/27) |
| [`backup/pr28-source-f84187b`](https://github.com/casper0217/ppadeon/tree/backup/pr28-source-f84187b) | #28 병합 전 사진 작업 원본 | [#28](https://github.com/casper0217/ppadeon/pull/28) |
| [`backup/main-pr28-27cb22e`](https://github.com/casper0217/ppadeon/tree/backup/main-pr28-27cb22e) | #28을 통합한 main | [#28](https://github.com/casper0217/ppadeon/pull/28) |
| [`backup/main-before-pr31-50b4c8e`](https://github.com/casper0217/ppadeon/tree/backup/main-before-pr31-50b4c8e) | #31 직전 main. 대체 추천까지 포함 | [#30](https://github.com/casper0217/ppadeon/pull/30) |
| [`backup/pr31-before-sync-2d6f1a5`](https://github.com/casper0217/ppadeon/tree/backup/pr31-before-sync-2d6f1a5) | 최신 main을 합치기 전의 키즈 작업 원본 | [#31](https://github.com/casper0217/ppadeon/pull/31) |
| [`backup/main-after-pr31-b87b051`](https://github.com/casper0217/ppadeon/tree/backup/main-after-pr31-b87b051) | 키즈 6곳과 대체 추천을 함께 검증한 main | [#31](https://github.com/casper0217/ppadeon/pull/31) |

## 기능과 환경별 백업

| 브랜치 | 보관한 시점과 내용 | 관련 PR |
| --- | --- | --- |
| [`backup/main-before-admin-ed01b4d`](https://github.com/casper0217/ppadeon/tree/backup/main-before-admin-ed01b4d) | 관리자 기능 반영 전 main | — |
| [`backup/pre-admin-80f6ea9`](https://github.com/casper0217/ppadeon/tree/backup/pre-admin-80f6ea9) | 관리자 변경 전 미리보기와 OAuth 배포 설정. 실제 커밋은 `271c520` | — |
| [`backup/admin-9627534`](https://github.com/casper0217/ppadeon/tree/backup/admin-9627534) | 회원 관리와 입점 심사 반영 후 | — |
| [`backup/qa-studio-38d7d43`](https://github.com/casper0217/ppadeon/tree/backup/qa-studio-38d7d43) | QA 회원과 포트폴리오 연결 | — |
| [`backup/qa-logins-5ed3a12`](https://github.com/casper0217/ppadeon/tree/backup/qa-logins-5ed3a12) | 관리자 재인증을 거친 QA 로그인 정보 조회 | — |
| [`backup/local-postgres-4eeccbf`](https://github.com/casper0217/ppadeon/tree/backup/local-postgres-4eeccbf) | 로컬 PostgreSQL과 내부망 HTTPS 전환 | — |
| [`backup/studio-tools-after-28`](https://github.com/casper0217/ppadeon/tree/backup/studio-tools-after-28) | #28 이후 설치 도구, 접근 제어와 ZIP 납품 통합 | — |
| [`backup/main-studio40-efe111a`](https://github.com/casper0217/ppadeon/tree/backup/main-studio40-efe111a) | QA 스튜디오 40곳의 회원·원본·포트폴리오 연결 | — |
| [`backup/main-member-studios-c7fa869`](https://github.com/casper0217/ppadeon/tree/backup/main-member-studios-c7fa869) | 회원 스튜디오만 표시하는 탐색 화면 | — |
| [`backup/main-guide-photos-7708ba3`](https://github.com/casper0217/ppadeon/tree/backup/main-guide-photos-7708ba3) | 촬영 가이드 사진 교체 | — |
| [`backup/26.12.29`](https://github.com/casper0217/ppadeon/tree/backup/26.12.29) | 챗봇 작업 보존본. main 전체의 복구 기준으로 사용하기 전에 차이 확인 | — |

## 내 브랜치의 반영 여부 확인

```powershell
git fetch origin
git branch -r --merged origin/main
git branch -r --no-merged origin/main
```

위 목록은 로컬에 남은 원격 추적 기록을 기준으로 해. GitHub에서 삭제된 이름이 보이면 [실제 원격 목록](https://github.com/casper0217/ppadeon/branches/all)과 대조해. 아래 명령은 특정 작업 브랜치에만 있는 커밋과 공통 조상 이후의 변경 파일을 보여 줘.

```powershell
git log --oneline origin/main..origin/feature/otgyeol-work-order
git diff --stat origin/main...origin/feature/otgyeol-work-order
```
