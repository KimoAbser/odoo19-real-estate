@echo off
setlocal
cd /d "%~dp0"
set DB=realestate_test
set RC=0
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
type nul > logs\test.log

docker compose pull --policy missing
if errorlevel 1 goto :fail
docker compose up -d --wait db
if errorlevel 1 goto :fail
docker compose exec -T db dropdb -U odoo --if-exists --force %DB%
if errorlevel 1 goto :fail

echo [1/3] Installing accounting
docker compose run --rm -T odoo odoo -d %DB% --stop-after-init -i account >> logs\test.log 2>&1
if errorlevel 1 goto :fail

echo [2/3] Installing and testing the modules
docker compose run --rm -T odoo odoo -d %DB% --stop-after-init -i re_report --test-enable --test-tags /re_base,/re_sale,/re_finance,/re_report >> logs\test.log 2>&1
if errorlevel 1 set RC=1

echo [3/3] Installing and testing the demo data
docker compose run --rm -T odoo odoo -d %DB% --stop-after-init -i re_demo --test-enable --test-tags /re_demo >> logs\test.log 2>&1
if errorlevel 1 set RC=1

echo.
echo Summary:
findstr /c:"tests when loading" logs\test.log
if errorlevel 1 set RC=1
findstr /c:"of 0 tests when loading" logs\test.log >nul
if not errorlevel 1 set RC=1
if "%RC%"=="0" (echo ALL TESTS PASSED) else (echo TESTS FAILED - see logs\test.log)
pause
exit /b %RC%

:fail
echo.
echo FAILED. Last lines of logs\test.log:
powershell -NoProfile -Command "Get-Content logs\test.log -Tail 40"

:stop_fail
pause
exit /b 1
