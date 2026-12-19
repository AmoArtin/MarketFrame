@echo off
cd /d "%~dp0"
call setup.bat
if errorlevel 1 exit /b 1
cd /d "%~dp0backend"
"%VPY%" -m pytest -q tests
pause
