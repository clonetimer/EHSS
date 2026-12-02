@echo off
setlocal
cd /d "%~dp0"
if not exist "runtime\python\python.exe" (
  echo [EHSS] Missing bundled Python.
  pause
  exit /b 1
)
"runtime\python\python.exe" preview_selftest.py --check-only
if errorlevel 1 pause
