@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not defined QA_ADMIN_IP if exist "runtime\qa-admin-ip.txt" set /p "QA_ADMIN_IP=" < "runtime\qa-admin-ip.txt"
chcp 65001 >nul
set "PPA_WIFI="
for /f "usebackq delims=" %%I in (`powershell.exe -NoProfile -Command "Get-NetIPAddress -InterfaceAlias 'Wi-Fi' -AddressFamily IPv4 -AddressState Preferred | Where-Object { $_.IPAddress -like '192.168.0.*' -and $_.PrefixLength -eq 24 } | Select-Object -First 1 -ExpandProperty IPAddress"`) do set "PPA_WIFI=%%I"
if not defined PPA_WIFI (
    echo Specify the private network via run-qa.cmd lan IPv4/24
    pause
    exit /b 1
)
echo Local admin: http://127.0.0.1:8715/admin
echo Team: https://%PPA_WIFI%:8715/
call run-qa.cmd lan %PPA_WIFI%/24
if errorlevel 1 pause
