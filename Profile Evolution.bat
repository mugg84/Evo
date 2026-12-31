@echo off
setlocal
cd /d "%~dp0"
for %%P in (".venv\Scripts\python.exe" "venv\Scripts\python.exe" "env\Scripts\python.exe") do (
  if exist "%%~P" (
    "%%~P" profile_evolution.py %1
    goto done
  )
)
python profile_evolution.py %1
:done
pause
