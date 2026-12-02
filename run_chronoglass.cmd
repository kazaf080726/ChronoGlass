@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo [ChronoGlass] .venv was not found.
  echo Please create the virtual environment and install requirements.lock.txt first.
  pause
  exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" "main.py"
endlocal
