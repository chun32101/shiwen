@echo off
setlocal
chcp 65001 >nul
set "SHIWEN_NO_SAVE=1"
if /i "%~1"=="--no-open" (
    "%~dp0拾文.exe" --no-open
) else (
    "%~dp0拾文.exe"
)
exit /b %errorlevel%
