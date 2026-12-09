@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_job.ps1" -Mode observe -Job solo
set RC=%ERRORLEVEL%
echo Exit code: %RC%
pause
exit /b %RC%
