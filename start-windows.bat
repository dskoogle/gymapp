@echo off
cd /d "%~dp0"
where py >nul 2>nul && (set PY=py) || (set PY=python)
if not exist .venv (
  echo First run: setting things up. This takes a minute or two...
  %PY% -m venv .venv || (echo Python isn't installed. Get it from https://www.python.org/downloads/ and tick "Add python.exe to PATH". & pause & exit /b)
  .venv\Scripts\python -m pip install --upgrade pip >nul
  .venv\Scripts\python -m pip install -r requirements.txt || (echo Install failed. & pause & exit /b)
)
.venv\Scripts\python run.py
pause
