@echo off
cd /d "%~dp0"
call settings.bat
call setup.bat
if errorlevel 1 exit /b 1
cd /d "%~dp0backend"
set "DB_PATH=%~dp0data\marketframe-demo.db"
set "WAL_DIR=%~dp0data\wal-demo"
set "BINANCE_WS_URL=ws://127.0.0.1:9443"
set "BINANCE_REST_URL=http://127.0.0.1:9443"
set "MOCK_SYMBOLS=BTCUSDT,ETHUSDT,SOLUSDT"
set "DROP_RATE=0.02"
echo Starting demo feed...
start "MarketFrameMock" /min "%VPY%" -m uvicorn app.mock_feed:app --host 127.0.0.1 --port 9443 --log-level error
timeout /t 3 /nobreak >nul
start "" cmd /c "timeout /t 6 /nobreak >nul & start http://127.0.0.1:8000"
echo.
echo MarketFrame DEMO is running at http://127.0.0.1:8000
echo To stop: close this window or press Ctrl+C
echo.
"%VPY%" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --log-level error
taskkill /f /fi "WINDOWTITLE eq MarketFrameMock*" >nul 2>nul
pause
