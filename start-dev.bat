@echo off
chcp 65001 >nul
setlocal
echo ====================================================
echo   DocPulse AI - 本地开发一键启动脚本
echo ====================================================

set "ROOT=%~dp0"
if exist "C:\Program Files\nodejs" set "PATH=C:\Program Files\nodejs;%PATH%"

:: 1. 自动检查并初始化 Python 后端虚拟环境
if not exist "%ROOT%backend\.venv\Scripts\uvicorn.exe" (
    echo [初始化] 未检测到后端 .venv，正在自动创建虚拟环境并安装依赖...
    pushd "%ROOT%backend"
    python -m venv .venv
    if errorlevel 1 (
        echo [错误] 创建 Python 虚拟环境失败，请确认已安装 Python 3.11+。
        popd
        pause
        exit /b 1
    )
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [错误] 后端依赖安装失败，请检查网络连接。
        popd
        pause
        exit /b 1
    )
    popd
)

:: 2. 自动检查并安装前端依赖
if not exist "%ROOT%frontend\node_modules\.bin\vite.cmd" (
    echo [初始化] 未检测到前端 node_modules，正在自动执行 npm install...
    pushd "%ROOT%frontend"
    call npm.cmd install
    if errorlevel 1 (
        echo [错误] 前端依赖安装失败，请确认已安装 Node.js 20+。
        popd
        pause
        exit /b 1
    )
    popd
)

echo.
echo [1/2] 启动后端 FastAPI 服务 (http://127.0.0.1:8000)...
start "DocPulse Backend (FastAPI)" cmd /k "cd /d ""%ROOT%backend"" && .venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000"

echo [2/2] 启动前端 Vite 服务 (http://localhost:5173)...
start "DocPulse Frontend (Vite)" cmd /k "set ""PATH=C:\Program Files\nodejs;%PATH%"" && cd /d ""%ROOT%frontend"" && npm.cmd run dev"

echo.
echo 启动命令已发出：
echo   前端开发地址: http://localhost:5173
echo   后端接口文档: http://127.0.0.1:8000/docs
echo.
pause
