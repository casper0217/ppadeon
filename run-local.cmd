@echo off
setlocal
cd /d "%~dp0web" || exit /b 1
if not "%~1"=="" if /i not "%~1"=="build" (
    echo Usage: run-local.cmd [build]
    exit /b 1
)
if not exist "node_modules\.bin\vite.cmd" (
    call ".\npm.cmd" ci
    if errorlevel 1 goto failed
)
call ".\npm.cmd" run build
if errorlevel 1 goto failed
if /i "%~1"=="build" exit /b 0
if not exist ".venv\Scripts\python.exe" (
    echo Python environment missing. See web\README.md.
    goto failed
)
echo Local demo: http://127.0.0.1:8715/  -  Press Ctrl+C to stop.
call ".\run-demo.cmd"
if errorlevel 1 goto failed
exit /b 0

:failed
if "%~1"=="" pause
exit /b 1
