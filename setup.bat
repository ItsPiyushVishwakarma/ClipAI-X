@echo off
setlocal
title ClipAi-X Setup - developed by Piyush
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
echo.
echo   =============================================
echo     ClipAi-X setup  ^|  developed by Piyush
echo   =============================================
echo.

REM ---- 1. get "uv" (fast Python manager; installs the right Python automatically)
set "UV=uv"
where uv >nul 2>nul
if errorlevel 1 (
  where python >nul 2>nul
  if not errorlevel 1 (
    python -m pip install --user --quiet --upgrade uv
    set "UV=python -m uv"
  ) else (
    echo Installing uv...
    powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
    set "UV=%USERPROFILE%\.local\bin\uv.exe"
  )
)

REM ---- 2. create a private Python 3.12 environment in .venv
echo [1/3] Creating Python environment...
if exist .venv\Scripts\python.exe (
  echo       already there - updating packages only.
  echo       Tip: close ClipAi-X ^(run.bat / share.bat windows^) before running setup.
) else (
  %UV% venv .venv --python 3.12
  if errorlevel 1 goto :fail
)

REM ---- 3. install packages
echo [2/3] Installing packages (first time takes a few minutes)...
%UV% pip install --python .venv\Scripts\python.exe -r requirements.txt
if errorlevel 1 goto :fail

REM ---- 4. FFmpeg, fonts, AI model
echo [3/3] Getting FFmpeg, fonts and AI model...
.venv\Scripts\python.exe scripts\fetch_assets.py
if errorlevel 1 goto :fail

echo.
echo   All done! Double-click run.bat to start ClipAi-X.
echo.
pause
exit /b 0

:fail
echo.
echo   Setup failed. Check your internet connection and try again.
pause
exit /b 1
