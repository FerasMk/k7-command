@echo off
chcp 65001 >nul
title K7 COMMAND
cd /d "%~dp0"

where py >nul 2>nul && (set "PY=py -3") || (set "PY=python")

if not exist ".venv\Scripts\python.exe" (
    echo.
    echo  [K7 COMMAND] First run - preparing the program, this takes 1-3 minutes...
    echo.
    %PY% -m venv .venv || goto nopython
)

rem install libraries the first time, and again whenever requirements.txt changes
fc /b requirements.txt ".venv\installed.flag" >nul 2>nul
if errorlevel 1 (
    echo  [K7 COMMAND] Installing / updating libraries...
    ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check --upgrade pip >nul
    ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt || goto piperr
    copy /y requirements.txt ".venv\installed.flag" >nul
)

start "" ".venv\Scripts\pythonw.exe" main.py %*
exit /b 0

:nopython
echo.
echo  Python is not installed.
echo  Download it from https://www.python.org/downloads/
echo  and tick "Add python.exe to PATH" during install, then run START.bat again.
echo.
pause
exit /b 1

:piperr
echo.
echo  Installing the libraries failed. Check your internet connection and run START.bat again.
echo.
pause
exit /b 1
