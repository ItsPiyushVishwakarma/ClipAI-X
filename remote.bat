@echo off
REM ClipAi-X - use it from your phone / laptop anywhere (private, free) via Tailscale
REM Developed by Piyush
setlocal
cd /d "%~dp0"
title ClipAi-X remote access

set "TS=tailscale"
where tailscale >nul 2>nul || set "TS=%ProgramFiles%\Tailscale\tailscale.exe"
if not exist "%TS%" if not "%TS%"=="tailscale" (
  echo.
  echo  Tailscale is not installed yet. One-time setup ^(free, 2 minutes^):
  echo    1. Install Tailscale on THIS PC and sign in   - opening the download page...
  echo    2. Install the Tailscale app on your phone and sign in with the SAME account
  echo    3. Run remote.bat again
  echo.
  start "" https://tailscale.com/download/windows
  pause
  exit /b 1
)

REM start ClipAi-X in its own window if it is not running yet
powershell -NoProfile -Command "try{(New-Object Net.Sockets.TcpClient('127.0.0.1',7860)).Close();exit 0}catch{exit 1}" >nul 2>nul
if errorlevel 1 (
  start "ClipAi-X" cmd /c "set PYTHONUTF8=1&& .venv\Scripts\python.exe app.py --no-browser"
  timeout /t 6 >nul
)

echo.
echo  Sharing ClipAi-X privately to your own Tailscale devices...
"%TS%" serve --bg 7860
if errorlevel 1 (
  echo.
  echo  If Tailscale asked you to enable HTTPS, open the link it printed, click Enable, and run remote.bat again.
  pause
  exit /b 1
)
echo.
echo  ================================================================
echo   Open the https://....ts.net address shown above on your phone
echo   or laptop ^(Tailscale app must be ON there^). Keep this PC on.
echo   To stop sharing:  tailscale serve reset
echo  ================================================================
"%TS%" serve status
pause
