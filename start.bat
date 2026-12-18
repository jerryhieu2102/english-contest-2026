@echo off
cd /d "%~dp0"
set "PY_CMD=py -3"
where py >nul 2>nul
if errorlevel 1 (
  where python >nul 2>nul
  if errorlevel 1 (echo Install Python 3.11+ from python.org first. & pause & exit /b 1)
  set "PY_CMD=python"
)
if not exist .venv\Scripts\python.exe (
  %PY_CMD% -m venv .venv
  if errorlevel 1 (pause & exit /b 1)
)
.venv\Scripts\python.exe -c "import aiohttp" >nul 2>nul
if errorlevel 1 (
  .venv\Scripts\python.exe -m pip --disable-pip-version-check install -r requirements.txt
  if errorlevel 1 (pause & exit /b 1)
)
.venv\Scripts\python.exe server.py
pause
