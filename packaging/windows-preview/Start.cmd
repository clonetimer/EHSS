@echo off
cd /d "%~dp0"
py -3 preview_selftest.py --launch
if errorlevel 1 pause
