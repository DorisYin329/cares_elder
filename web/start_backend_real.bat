@echo off
chcp 65001 >nul
rem ===== CarePath 真實 GPS 模式（正式資料庫 cares.db）=====
rem 說明：使用 database_design\cares.db；啟動前自動備份；綁定 0.0.0.0 讓同一 Wi-Fi 的手機可連線；不含展示登入。
rem 關閉此視窗即停止服務。若程式意外結束，會在 5 秒後自動重新啟動。
cd /d %~dp0backend
python -m pip install -r ..\requirements-web.txt
set CAREPATH_DATA_MODE=real
set CARES_DB=%~dp0..\database_design\cares.db
set CAREPATH_HOST=0.0.0.0
set CAREPATH_PORT=5000
rem 之後有固定網址時再設定，例如：set CAREPATH_PUBLIC_URL=https://example.invalid
if not exist "%~dp0..\database_design\backups" mkdir "%~dp0..\database_design\backups"
for /f %%i in ('powershell -nologo -command "Get-Date -Format yyyyMMdd_HHmmss"') do set TS=%%i
copy /y "%CARES_DB%" "%~dp0..\database_design\backups\cares_%TS%.db" >nul
echo 已備份資料庫到 database_design\backups\cares_%TS%.db
:run
python app.py
echo [%date% %time%] 服務已停止，5 秒後重新啟動（Ctrl+C 可結束）...
timeout /t 5 /nobreak >nul
goto run
