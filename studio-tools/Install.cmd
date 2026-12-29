@echo off
setlocal
set "DEST=%LOCALAPPDATA%\Ppadeon\Delivery"
if not exist "%DEST%" mkdir "%DEST%" || exit /b 1
copy /Y "%~dp0Delivery.html" "%DEST%\Delivery.html" >nul || exit /b 1
copy /Y "%DEST%\Delivery.html" "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Ppadeon Delivery.html" >nul || exit /b 1
start "" "%DEST%\Delivery.html"
