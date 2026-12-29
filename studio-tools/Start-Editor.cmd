@echo off
setlocal
cd /d "%~dp0" || exit /b 1
".venv\Scripts\python.exe" install_assets.py || (pause & exit /b 1)
".venv\Scripts\python.exe" -B app\start.py
if errorlevel 1 pause
