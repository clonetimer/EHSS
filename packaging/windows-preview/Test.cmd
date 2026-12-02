@echo off
setlocal
cd /d "%~dp0"
if not exist "runtime\python\python.exe" (
  echo [EHSS] Bundled Python runtime is missing.
  pause
  exit /b 1
)
"runtime\python\python.exe" preview_selftest.py > test-results.log 2>&1
set RESULT=%ERRORLEVEL%
type test-results.log
if not "%RESULT%"=="0" (
  echo [EHSS] Test failed. Full log: %CD%\test-results.log
  pause
)
exit /b %RESULT%
