@echo off
REM ===================================================================
REM  BodyDash - instalacao para desenvolvimento/execucao a partir
REM  do codigo fonte (nao e necessario se voce usa o .exe pronto).
REM ===================================================================
setlocal
cd /d "%~dp0\.."

python --version 2>NUL
if errorlevel 1 (
    echo ERRO: instale o Python 3.11 de 64 bits e marque "Add to PATH".
    exit /b 1
)

if not exist ".venv" python -m venv .venv || exit /b 1
call .venv\Scripts\activate.bat || exit /b 1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt || exit /b 1
python -m pip install -e . || exit /b 1

echo.
echo Instalacao concluida.  Para jogar:  scripts\run.bat
echo Para conferir as cameras:           .venv\Scripts\python -m bodydash --list-cameras
endlocal
