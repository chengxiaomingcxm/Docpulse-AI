@echo off
setlocal
title DocPulse AI
echo ====================================================
echo   DocPulse AI - One-Click Local Launcher
echo ====================================================

set "ROOT=%~dp0"
if exist "C:\Program Files\nodejs" set "PATH=C:\Program Files\nodejs;%PATH%"

if exist "%ROOT%backend\.venv\Scripts\uvicorn.exe" goto check_frontend_dist
echo [Setup 1/2] Creating Python virtualenv and installing backend deps...
pushd "%ROOT%backend"
python -m venv .venv
if errorlevel 1 goto err_backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto err_backend
popd

:check_frontend_dist
if exist "%ROOT%frontend\dist\index.html" goto launch
echo [Setup 2/2] Building frontend UI bundle...
pushd "%ROOT%frontend"
if not exist "node_modules\.bin\vite.cmd" (
    call npm.cmd install
    if errorlevel 1 goto err_frontend
)
call npm.cmd run build
if errorlevel 1 goto err_frontend
popd

:launch
echo.
echo Starting DocPulse AI at http://127.0.0.1:8000 ...
echo Browser will open automatically in 2 seconds.
echo Keep this window open while using the app (Press Ctrl+C to stop).
echo.

start "" /b cmd /c "timeout /t 2 /nobreak >nul && start http://127.0.0.1:8000"
cd /d "%ROOT%backend"
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
pause
exit /b 0

:err_backend
echo [ERROR] Backend setup failed. Please ensure Python 3.11+ is installed.
popd
pause
exit /b 1

:err_frontend
echo [ERROR] Frontend build failed. Please ensure Node.js 20+ is installed.
popd
pause
exit /b 1