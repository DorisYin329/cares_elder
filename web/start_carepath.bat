@echo off
chcp 65001 >nul
cd /d %~dp0backend
python -m pip install -r ..\requirements-web.txt
rem Demo mode: shows the quick-login panel (demo database copy only). Remove the next line in production.
set CAREPATH_MODE=demo
echo.
echo 啟動後請用瀏覽器開 http://localhost:5000
python app.py
pause
