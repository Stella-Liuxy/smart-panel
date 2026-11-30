@echo off
rem 只启动后端（不弹窗口），在浏览器打开 http://127.0.0.1:8000 即可看到界面
cd /d "%~dp0"
.venv\Scripts\python -m server.app
pause
