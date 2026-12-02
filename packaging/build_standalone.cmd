@echo off
setlocal
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo [ChronoGlass] .venv not found.
  exit /b 1
)
if not exist "pysidedeploy.spec" (
  echo [ChronoGlass] pysidedeploy.spec not found.
  exit /b 1
)
echo Building ChronoGlass standalone with Nuitka 4.1.1...
".venv\Scripts\pyside6-deploy.exe" -c pysidedeploy.spec -f
set "CODE=%ERRORLEVEL%"
echo Build exit code: %CODE%
exit /b %CODE%
