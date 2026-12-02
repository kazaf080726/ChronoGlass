@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo [ChronoGlass] .venv was not found.
  echo Please follow README.md to create the virtual environment and install requirements.
  pause
  exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" "main.py"
endlocal
