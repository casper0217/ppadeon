@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "NODE_DIR=%~dp0.tools\node"
if not exist "%NODE_DIR%\node.exe" goto missing
if not exist "%NODE_DIR%\node_modules\npm\bin\npm-cli.js" goto missing
set "PATH=%NODE_DIR%;%PATH%"
"%NODE_DIR%\node.exe" "%NODE_DIR%\node_modules\npm\bin\npm-cli.js" %*
exit /b %errorlevel%

:missing
echo Project Node.js 24 and npm not found. Check web\.tools\node. 1>&2
exit /b 1
