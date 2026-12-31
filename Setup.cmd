@echo off
setlocal
cd /d "%~dp0" || goto failed
where uv >nul 2>nul || goto missing
uv sync --locked --python 3.12 || goto failed
".venv\Scripts\python.exe" -c "import sys, numpy, arcade; print('Python',sys.version.split()[0], ' NumPy',numpy.__version__, ' Arcade',arcade.__version__)" || goto failed
echo SETUP OK
pause
exit /b 0
:missing
echo uv was not found on PATH.
:failed
echo SETUP FAILED. See the error above.
pause
exit /b 1
