# 빠던 스튜디오 체험관 운영

[체험관 열기](https://seasac-86bb2.web.app/explore)

운영 Supabase 프로젝트의 별도 스키마 `ppadeon_preview.studios`에 가상 업체만 저장한다. 같은 프로젝트의 저장 공간과 사용량을 공유한다. 실제 회원이 아니므로 로그인, 북마크, 의뢰 수신, 관리자 회원 관리와 연결되지 않는다. 견적 계산과 모의 의뢰는 브라우저 안에서만 처리한다.

## 확인 방법

1. 로그인하지 않은 상태에서 스튜디오 찾기를 연다. 실제 입점 업체가 등록되면 **체험관 보기**를 눌러 전환한다.
2. **결빛 37**을 검색한다. 고스트컷 10컷은 220,000원이다. 촬영일로부터 달력 기준 4일 뒤가 예상 납품일이다.
3. **모의 의뢰 확인**을 누른다. 모의 결과는 화면을 닫으면 사라진다. 실제 주문과 결제는 발생하지 않는다.
4. 계약 이후 전체 시연은 별도 로컬 `run-local.cmd`의 브랜드·스튜디오 시연 계정을 사용한다.

## 데이터를 갱신할 때

- 기본 목록은 `data/studios/studios.json`과 `web/backend/demo_catalog.py`의 시연 계정 및 사진을 함께 사용한다. 기존 고유 ID를 유지한다.
- 추가 가상 업체는 `data/studios/preview.json`에 등록한다. 음수 ID(-1001 이하), 가상 표시, 단가, 최소 수량, 납기, 사진 경로를 확인한다. 실제 업체 정보와 개인정보를 입력하지 않는다.
- 기본 40곳의 최소 수량과 납기는 동기화 도구에서 정한 시연용 예시다. 새 이름은 실제 업체와 우연히 일치할 수 있다.
- 담당자는 등록 전에 검토하고 아래 명령을 저장소 루트에서 순서대로 실행한다. 첫 명령은 로컬 검사만 수행한다. 두 번째 명령은 루트 .env에 지정된 DB의 시연 테이블에 쓰므로 배포 담당자만 실행한다. 기존 행을 자동 삭제하지 않는다.

```powershell
.\web\.venv\Scripts\python.exe deploy/preview_studios.py
.\web\.venv\Scripts\python.exe deploy/preview_studios.py --apply
```

## 배포 및 점검

사진 파일 또는 웹 코드가 바뀌면 전체 배포가 필요하다. 체험관 기능을 끄려면 배포 시 `-PreviewCatalog 0`을 지정한다. 데이터는 삭제되지 않는다. 운영 서버에서 `PPA_DEMO`는 항상 0으로 유지한다.

```powershell
.\deploy\firebase.ps1 -Deploy -PreviewCatalog 1
cd web
.\.tools\node\node.exe tests/browser/preview-catalog.mjs
```
