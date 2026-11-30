@echo off
rem 带控制台的调试启动（能看到后端日志和报错）
cd /d "%~dp0"
.venv\Scripts\python.exe launcher.py
pause
