@echo off
setlocal
cd /d "%~dp0" || exit /b 1
chcp 65001 >nul
py -3.12 -V || goto failed
echo 옷결 4.0 - Python 전용 환경을 만들고 명시된 패키지를 인터넷에서 설치합니다.
echo 필요한 모델을 보유한 경우 패키지의 app 폴더에 넣어 주세요.
pause
py -3.12 -m venv .venv || goto failed
".venv\Scripts\python.exe" -m pip install --only-binary=:all: -r requirements-win312-tested.txt || goto failed
".venv\Scripts\python.exe" install_assets.py || goto assets
echo 설치 완료. 다음부터는 Start-Editor.cmd를 실행하세요.
call Start-Editor.cmd
exit /b
:assets
echo 모델이 누락되었거나 버전이 다릅니다. assets.json에 지정된 파일을 app 폴더에 넣고 다시 시도하세요.
pause
exit /b 1
:failed
echo Windows x64용 Python 3.12와 py 실행기, 네트워크 연결을 확인하세요.
pause
exit /b 1
