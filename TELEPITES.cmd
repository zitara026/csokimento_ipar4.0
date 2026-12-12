@echo off
cd /d "%~dp0"
py -3.12 -m venv .venv
if errorlevel 1 (echo Python 3.12 szukseges. & pause & exit /b 1)
.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
if errorlevel 1 (echo A telepites sikertelen. & pause & exit /b 1)
echo Telepites kesz. Inditsd a HELYI_MEGTEKINTES.cmd fajlt.
pause
