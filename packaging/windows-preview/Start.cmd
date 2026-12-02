@echo off
setlocal
cd /d "%~dp0"
if not exist "runtime\python\python.exe" (
  echo [EHSS] Bundled Python runtime is missing.
  pause
  exit /b 1
)
"runtime\python\python.exe" preview_selftest.py --launch
if errorlevel 1 pause
