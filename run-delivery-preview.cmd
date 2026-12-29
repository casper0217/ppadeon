@echo off
setlocal
cd /d "%~dp0web" || exit /b 1
set "PATH=%CD%\.tools\node;%PATH%"
node node_modules\typescript\bin\tsc --noEmit || goto failed
node node_modules\vite\bin\vite.js build --outDir build/zip-preview || goto failed
cd ..
echo Preview http://127.0.0.1:8716/login
web\.venv\Scripts\python.exe -B localqa\preview_delivery.py
if not errorlevel 1 exit /b 0
:failed
pause
exit /b 1
