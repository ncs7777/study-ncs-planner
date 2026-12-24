@echo off
cd /d "%~dp0"

docker compose build auth-service plan-service social-service || goto :fail

echo.
echo ===== auth-service =====
docker compose run --rm --no-deps auth-service pytest || goto :fail
echo.
echo ===== plan-service =====
docker compose run --rm --no-deps plan-service pytest || goto :fail
echo.
echo ===== social-service =====
docker compose run --rm --no-deps social-service pytest || goto :fail

echo.
echo ALL TESTS PASSED
pause
exit /b 0

:fail
echo.
echo THERE ARE ERRORS, see the output above
pause
exit /b 1
