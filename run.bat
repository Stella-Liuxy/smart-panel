@echo off
rem 一键启动桌面窗口（无控制台黑框）
cd /d "%~dp0"
start "" ".venv\Scripts\pythonw.exe" launcher.py
