@echo off
setlocal
cd /d "%~dp0"
set DB=realestate
if exist .env for /f "usebackq tokens=1,2 delims==" %%a in (".env") do if "%%a"=="ODOO_PORT" set ODOO_PORT=%%b
if "%ODOO_PORT%"=="" set ODOO_PORT=8069
where docker >nul 2>&1
if errorlevel 1 (
    echo ERROR: Docker Desktop is not installed.
    goto :stop_fail
)
docker info >nul 2>&1
if errorlevel 1 (
    echo ERROR: Docker Desktop is not running. Start it, wait until it is ready, then run this file again.
    goto :stop_fail
)
if not exist logs mkdir logs
type nul > logs\install.log

echo [1/5] Starting PostgreSQL (the first run downloads the images)
docker compose pull --policy missing
if errorlevel 1 goto :fail
docker compose up -d --wait db
if errorlevel 1 goto :fail
docker compose stop odoo >nul 2>&1

echo [2/5] Installing accounting and the Arabic language (a few minutes)
docker compose run --rm -T odoo odoo -d %DB% --stop-after-init -i account --load-language=ar_001 >> logs\install.log 2>&1
if errorlevel 1 goto :fail

echo [3/5] Installing the real estate modules
docker compose run --rm -T odoo odoo -d %DB% --stop-after-init -i re_report >> logs\install.log 2>&1
if errorlevel 1 goto :fail

echo [4/5] Creating the demo data
docker compose run --rm -T odoo odoo -d %DB% --stop-after-init -i re_demo >> logs\install.log 2>&1
if errorlevel 1 echo WARNING: demo data failed, see logs\install.log. Starting without it.

echo [5/5] Starting Odoo
docker compose up -d odoo
if errorlevel 1 goto :fail
timeout /t 15 /nobreak >nul
start "" http://localhost:%ODOO_PORT%
echo.
echo Ready: http://localhost:%ODOO_PORT%    user: admin    password: admin
pause
exit /b 0

:fail
echo.
echo FAILED. Last lines of logs\install.log:
powershell -NoProfile -Command "Get-Content logs\install.log -Tail 40"

:stop_fail
pause
exit /b 1
