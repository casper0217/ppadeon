@echo off
cd /d "%~dp0"
set PPA_DEMO=1
set "PPA_DATA=%~dp0data\demo-v24"
.venv\Scripts\python.exe -m uvicorn server:app --host 127.0.0.1 --port 8715 --no-access-log
