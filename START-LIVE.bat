@echo off
cd /d "%~dp0"
call settings.bat
call setup.bat
if errorlevel 1 exit /b 1
cd /d "%~dp0backend"
set "DB_PATH=%~dp0data\marketframe.db"
set "WAL_DIR=%~dp0data\wal"
start "" cmd /c "timeout /t 6 /nobreak >nul & start http://127.0.0.1:8000"
echo.
echo MarketFrame LIVE is running at http://127.0.0.1:8000
echo To stop: close this window or press Ctrl+C
echo.
"%VPY%" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --log-level error
pause
