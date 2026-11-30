@echo off
setlocal
cd /d "%~dp0"
echo This deletes the local database and all its data.
set /p ANSWER=Type YES to continue: 
if /i not "%ANSWER%"=="YES" exit /b 0
docker compose down -v
echo Done. Run run.bat to install again.
pause
