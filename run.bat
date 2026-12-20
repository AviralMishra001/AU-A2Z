@echo off
cd /d "%~dp0"
title AU A2Z
set PY=
python --version >nul 2>nul && set PY=python
if not defined PY py -3 --version >nul 2>nul && set PY=py -3
if not defined PY goto nopython
if not exist ".env" copy ".env.example" ".env" >nul
if not exist "venv\Scripts\activate.bat" %PY% -m venv venv
if not exist "venv\Scripts\activate.bat" goto novenv
call venv\Scripts\activate.bat
echo.
echo Installing packages. The first run takes a few minutes, please wait...
pip install -q -r requirements.txt
if errorlevel 1 goto pipfail
echo.
set PORT=8000
netstat -ano | findstr ":8000 " | findstr LISTENING >nul && set PORT=8001
echo Starting on http://localhost:%PORT% . The browser opens by itself once the app is ready. Keep this window open.
set AU_OPEN_PORT=%PORT%
uvicorn au.api:app --port %PORT%
echo.
echo The server stopped. Scroll up to see why.
pause
exit /b 0
:nopython
echo Python was not found. Install Python 3.11 or newer from python.org, tick "Add python.exe to PATH", then run this file again.
pause
exit /b 1
:novenv
echo Could not create the virtual environment.
pause
exit /b 1
:pipfail
echo Package install failed. Check your internet connection and try again.
pause
exit /b 1