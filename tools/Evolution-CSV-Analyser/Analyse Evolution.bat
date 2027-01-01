@echo off
setlocal
set "SCRIPT=%~dp0analyse_evolution.py"
if exist "%~dp0.venv\Scripts\python.exe" (
  "%~dp0.venv\Scripts\python.exe" "%SCRIPT%" %*
  goto done
)
if exist "%~dp0..\..\.venv\Scripts\python.exe" (
  "%~dp0..\..\.venv\Scripts\python.exe" "%SCRIPT%" %*
  goto done
)
where py >nul 2>nul
if not errorlevel 1 (
  py -3 "%SCRIPT%" %*
  goto done
)
where uv >nul 2>nul
if not errorlevel 1 (
  uv run --offline --no-project --python ">=3.9" "%SCRIPT%" %*
  goto done
)
python "%SCRIPT%" %*
:done
pause
