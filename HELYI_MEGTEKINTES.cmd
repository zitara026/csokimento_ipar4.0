@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo A projekt Python-kornyezete nem talalhato. Lasd a README fajlt.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -X utf8 -u -m csokimento.phone
echo.
echo A helyi megtekintes leallt.
pause
