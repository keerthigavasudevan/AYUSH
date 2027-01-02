@echo off
cd /d "%~dp0"
start "Flask" cmd /k "cd backend && venv\Scripts\python.exe app.py"
start "Frontend" cmd /k "py -m http.server 5500 --bind 127.0.0.1"
timeout /t 3 >nul
start http://127.0.0.1:5500/login.html
