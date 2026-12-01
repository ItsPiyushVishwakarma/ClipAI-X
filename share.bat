@echo off
title ClipAi-X share - developed by Piyush
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
if not exist .venv\Scripts\python.exe (
  echo ClipAi-X is not installed yet - running setup first...
  call setup.bat
)
.venv\Scripts\python.exe scripts\share.py
pause
