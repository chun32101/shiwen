@echo off
cd /d "%~dp0"
if exist "..\runtime\python.exe" (
  "..\runtime\python.exe" -B server.py
) else if exist "D:\anaconda3\python.exe" (
  set "PATH=D:\anaconda3;D:\anaconda3\Library\bin;%PATH%"
  "D:\anaconda3\python.exe" -B server.py
) else (
  python -B server.py
)
if errorlevel 1 pause
