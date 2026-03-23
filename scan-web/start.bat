@echo off
echo ============================================
echo   AI 安全静态扫描平台 - 启动脚本
echo ============================================

:: 启动后端 (端口 8000)
echo [1/2] 启动后端 API 服务 (http://localhost:8000) ...
start "Nova Backend" cmd /k "cd /d %~dp0backend && python -X utf8 -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload"

:: 等待后端启动
timeout /t 3 /nobreak > nul

:: 启动前端 (端口 5173)
echo [2/2] 启动前端开发服务 (http://localhost:5173) ...
start "Nova Frontend" cmd /k "cd /d %~dp0frontend && npm run dev"

echo.
echo 服务已启动！
echo   后端 API:  http://localhost:8000
echo   前端 UI:   http://localhost:5173
echo   API 文档:  http://localhost:8000/docs
echo.
pause
