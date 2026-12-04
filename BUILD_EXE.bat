@echo off
chcp 65001 >nul
title K7 COMMAND - build
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo  Run START.bat once first.
    pause
    exit /b 1
)

echo.
echo  [1/4] Installing the build tool...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q pyinstaller || goto err

echo  [2/4] Making the icon...
".venv\Scripts\python.exe" tools\make_icon.py || goto err

echo  [3/4] Building "K7 COMMAND.exe" (takes a few minutes)...
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name "K7 COMMAND" --icon k7.ico ^
  --collect-data speech_recognition ^
  --hidden-import pyttsx3.drivers --hidden-import pyttsx3.drivers.sapi5 ^
  --hidden-import comtypes.client --hidden-import comtypes.stream ^
  --hidden-import pycaw.pycaw --hidden-import encodings.idna ^
  --exclude-module tkinter ^
  main.py > build_log.txt 2>&1 || goto err

echo  [4/4] Making the installer "K7-COMMAND-Setup.exe"...
".venv\Scripts\python.exe" tools\make_installer.py || goto err

echo.
echo  DONE!
echo    dist\K7-COMMAND-Setup.exe   ^<-- share this one with people
echo    dist\K7 COMMAND.exe         ^<-- portable version (no install)
echo.
explorer dist
exit /b 0

:err
echo.
echo  BUILD FAILED - details are in build_log.txt
pause
exit /b 1
