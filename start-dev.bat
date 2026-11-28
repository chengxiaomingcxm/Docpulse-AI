@echo off
chcp 65001 >nul
echo ====================================================
echo   DocPulse AI - 本地开发一键启动脚本
echo ====================================================
set "PATH=C:\Program Files\nodejs;%PATH%"

echo [1/2] 启动后端 FastAPI 服务 (http://127.0.0.1:8000)...
start "DocPulse Backend (FastAPI)" cmd /k "cd /d %~dp0backend && .venv\Scripts\uvicorn.exe app.main:app --reload --port 8000"

echo [2/2] 启动前端 Vite 服务 (http://localhost:5173)...
start "DocPulse Frontend (Vite)" cmd /k "cd /d %~dp0frontend && npm.cmd run dev"

echo.
echo 启动命令已发出：
echo   前端地址: http://localhost:5173
echo   接口文档: http://127.0.0.1:8000/docs
pause
