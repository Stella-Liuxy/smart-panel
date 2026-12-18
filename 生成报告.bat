@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo.
echo  ============================================
echo    XiaoJiang Craft - Generate all reports
echo    (press Enter after each report)
echo  ============================================
echo.

echo  [1/6] skills
.venv\Scripts\python -m app.inspect skills --out skill_report.json
echo.
pause

echo  [2/6] custom
.venv\Scripts\python -m app.inspect custom --out custom_report.json
echo.
pause

echo  [3/6] daemon
.venv\Scripts\python -m app.inspect daemon --out daemon_report.json
echo.
pause

echo  [4/6] review
.venv\Scripts\python -m app.inspect review --out review_report.json
echo.
pause

echo  [5/6] readiness
.venv\Scripts\python -m app.inspect readiness --out readiness_report.json
echo.
pause

echo  [6/6] parallel
.venv\Scripts\python -m app.inspect parallel --out parallel_report.json
echo.

echo  ============================================
echo    DONE - 6 reports generated in desktop-agent
echo  ============================================
pause
