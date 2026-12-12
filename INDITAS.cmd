@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo A projekt sajat Python-kornyezete nem talalhato. Lasd a README fajlt.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -X utf8 -m csokimento --strategy feedback --duration 360
echo.
echo A futas adatai a results mappaban talalhatok.
pause
