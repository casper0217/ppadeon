# 빠던 프로젝트

## 옷결 4.0 시험판
Windows에서 사진을 분리하고 고정핀과 집게를 보정하는 로컬 편집기입니다. 웹 플랫폼과 촬영 에이전트는 아직 포함하지 않습니다.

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
