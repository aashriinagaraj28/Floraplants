@echo off
cd /d "%~dp0frontend"
where npm >nul 2>nul && (call npm ci && call npm run build) || echo WARNING: frontend not rebuilt. Install Node.js to get the latest screens.
cd /d "%~dp0backend"
if not exist .venv\Scripts\python.exe python -m venv .venv || goto :fail
.venv\Scripts\python.exe -m pip install -r requirements.txt || goto :fail
.venv\Scripts\python.exe check_keys.py
start "" http://127.0.0.1:5000
.venv\Scripts\python.exe app.py
:fail
pause
