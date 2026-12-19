@echo off
set "PYCMD="
py -3 --version >nul 2>nul
if not errorlevel 1 set "PYCMD=py -3"
if not defined PYCMD (
  python --version >nul 2>nul
  if not errorlevel 1 set "PYCMD=python"
)
if not defined PYCMD (
  echo Python is not installed. Trying to install it automatically...
  winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
  echo.
  echo If the installation finished, CLOSE this window and double-click the file again.
  echo If it did not work, install Python from python.org and tick "Add python.exe to PATH".
  pause
  exit /b 1
)
if not exist "%~dp0.venv\Scripts\python.exe" (
  echo Creating environment...
  %PYCMD% -m venv "%~dp0.venv"
  if errorlevel 1 (
    echo Could not create the environment.
    pause
    exit /b 1
  )
)
if not exist "%~dp0.venv\installed.flag" (
  echo Installing packages - first time only, needs internet...
  "%~dp0.venv\Scripts\python.exe" -m pip install --upgrade pip >nul 2>nul
  "%~dp0.venv\Scripts\python.exe" -m pip install -r "%~dp0backend\requirements.txt"
  if errorlevel 1 (
    echo Package installation failed. Check your internet and try again.
    pause
    exit /b 1
  )
  echo ok> "%~dp0.venv\installed.flag"
)
set "VPY=%~dp0.venv\Scripts\python.exe"
exit /b 0
