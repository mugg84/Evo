@echo off
cd /d "%~dp0" || exit /b 1
".venv\Scripts\python.exe" main.py
if errorlevel 1 pause
