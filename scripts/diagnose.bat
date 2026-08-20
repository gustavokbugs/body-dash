@echo off
REM Relatorio de ambiente + lista de cameras.  Anexe a saida ao relatar
REM um problema (veja TROUBLESHOOTING.md).
setlocal
cd /d "%~dp0\.."
if exist ".venv\Scripts\python.exe" (
    set PY=.venv\Scripts\python.exe
) else (
    set PY=python
)
%PY% -m bodydash --diagnose
echo.
%PY% -m bodydash --list-cameras
pause
endlocal
