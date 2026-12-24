@echo off
setlocal
cd /d "%~dp0web" || exit /b 1
chcp 65001 >nul
set "PPA_WIFI="
for /f "usebackq delims=" %%I in (`powershell.exe -NoProfile -Command "Get-NetIPAddress -InterfaceAlias 'Wi-Fi' -AddressFamily IPv4 -AddressState Preferred | Where-Object { $_.IPAddress -like '192.168.0.*' -and $_.PrefixLength -eq 24 } | Select-Object -First 1 -ExpandProperty IPAddress"`) do set "PPA_WIFI=%%I"
.venv\Scripts\python.exe serve.py %*
if errorlevel 1 pause
