# 빠던 프로젝트

## 제품 촬영 중계 웹 v2.4

[웹과 옷결 통합 순서 및 팀 점검표](docs/integration.md)

웹과 옷결은 각각의 가상환경에서 실행합니다. 현재는 옷결에서 저장한 JPG·PNG를 웹에 직접 제출합니다. 웹 설치와 빌드를 마친 뒤 저장소 루트의 [내부망 실행 파일](run-ppadeon-lan.cmd)을 사용하세요.

[기업 서비스와 로그인 설정](web/README.md) · [v2.3 점검 기록](docs/web-v2.3.md) · [로컬 시연](http://127.0.0.1:8715/)

[개발 기획서](docs/v2.2/기획서-v2.2.md) · [개발 환경 점검](docs/v2.2/환경-점검.md) · [단계별 프롬프트](docs/v2.2/개발-프롬프트.md)

[설치 및 시연 안내](web/README.md) · 브랜드 의뢰, 스튜디오 견적·샘플·납품, 컷별 검수 및 관리자 구독 관리

## 옷결 4.0 시험판
Windows에서 사진을 분리하고 고정핀과 집게를 보정하는 로컬 편집기입니다. 웹과 별도로 실행하며 촬영 에이전트는 포함하지 않습니다.

### 개발 환경
Windows 64비트, Python 3.12 기준입니다. 아래 명령은 저장소 루트에서 실행하세요. D 드라이브 경로는 별도로 전달받은 옷결 4.0 실행 패키지의 app 폴더로 바꿔 주세요.

```powershell
cd otgyeol
py -3.12 -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
.venv/Scripts/python.exe install_assets.py D:/Otgyeol4/app
.venv/Scripts/python.exe app/start.py
```

설치 도구는 모델 4개와 고정핀 비교용 조각 3개의 체크섬을 검증하고 복사합니다. 코드 열람에는 필요 없습니다. 편집기는 로컬 브라우저에서 열리며 API 키가 필요 없습니다.

Photoshop 사용 시 옷결 PSD를 저장한 뒤 파일 → 스크립트 → 찾아보기에서 Otgyeol-Photoshop.jsx를 선택합니다. Photoshop 실기 검증은 남아 있습니다.
