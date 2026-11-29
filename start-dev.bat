@echo off
setlocal
echo ====================================================
echo   DocPulse AI - Local Dev Launcher
echo ====================================================

set "ROOT=%~dp0"
if exist "C:\Program Files\nodejs" set "PATH=C:\Program Files\nodejs;%PATH%"

if exist "%ROOT%backend\.venv\Scripts\uvicorn.exe" goto check_frontend
echo [Setup] Creating Python virtualenv and installing backend deps...
pushd "%ROOT%backend"
python -m venv .venv
if errorlevel 1 goto err_backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto err_backend
popd

:check_frontend
if exist "%ROOT%frontend\node_modules\.bin\vite.cmd" goto launch
echo [Setup] Installing frontend dependencies (npm install)...
pushd "%ROOT%frontend"
call npm.cmd install
if errorlevel 1 goto err_frontend
popd

:launch
echo.
echo [1/2] Starting Backend (FastAPI) at http://127.0.0.1:8000 ...
start "DocPulse Backend" cmd /k "cd /d %ROOT%backend && .venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000"

echo [2/2] Starting Frontend (Vite) at http://localhost:5173 ...
start "DocPulse Frontend" cmd /k "set PATH=C:\Program Files\nodejs;%PATH% && cd /d %ROOT%frontend && npm.cmd run dev"

echo.
echo Services launched!
echo   Frontend UI : http://localhost:5173
echo   Swagger API : http://127.0.0.1:8000/docs
echo.
pause
exit /b 0

:err_backend
echo [ERROR] Backend setup failed. Please ensure Python 3.11+ is installed.
popd
pause
exit /b 1

:err_frontend
echo [ERROR] Frontend setup failed. Please ensure Node.js 20+ is installed.
popd
pause
exit /b 1