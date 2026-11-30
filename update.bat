@echo off
setlocal
cd /d "%~dp0"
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
echo Updating the modules after a code change
docker compose up -d --wait db
docker compose stop odoo >nul 2>&1
docker compose run --rm odoo odoo -d realestate --stop-after-init -u re_base,re_sale,re_finance,re_report
if errorlevel 1 goto :stop_fail
docker compose up -d odoo
echo Done.
pause
exit /b 0

:stop_fail
pause
exit /b 1
