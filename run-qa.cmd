@echo off
setlocal
cd /d "%~dp0"
set "PY=web\.venv\Scripts\python.exe"
if not exist "%PY%" (
    echo See docs/local-qa.md for the QA host setup.
    exit /b 1
)
if /i "%~1"=="backup" (
    "%PY%" -B localqa\backup.py
    exit /b
)
if /i "%~1"=="stop" (
    "%PY%" -B localqa\serve.py stop
    exit /b
)
if /i "%~1"=="create-admin" (
    "%PY%" -B localqa\database.py create-admin
    exit /b
)
if /i "%~1"=="init" (
    "%PY%" -B localqa\database.py init
    exit /b
)
if /i "%~1"=="db-stop" (
    "%PY%" -B localqa\database.py stop
    exit /b
)
if /i "%~1"=="lan" (
    if "%~2"=="" goto usage
    "%PY%" -B localqa\serve.py "%~2"
    exit /b
)
if not "%~1"=="" goto usage
"%PY%" -B localqa\serve.py
exit /b
:usage
echo Usage: run-qa.cmd [init ^| create-admin ^| lan IPv4/24 ^| stop ^| backup ^| db-stop]
exit /b 1
