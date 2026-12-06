@echo off
cd /d "%~dp0"
python netpulse.py %*
if errorlevel 1 pause
