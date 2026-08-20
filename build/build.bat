@echo off
REM ===================================================================
REM  BodyDash - build da versao Windows
REM
REM  Uso:  build\build.bat
REM
REM  Gera dist\BodyDash\BodyDash.exe (pasta autocontida).
REM  Requer Python 3.11 (64 bits) no PATH.
REM ===================================================================
setlocal enabledelayedexpansion
cd /d "%~dp0\.."

echo.
echo [1/6] Verificando Python...
python --version 2>NUL
if errorlevel 1 (
    echo ERRO: Python nao encontrado no PATH. Instale o Python 3.11 de 64 bits.
    exit /b 1
)

echo.
echo [2/6] Criando/ativando o ambiente virtual .venv...
if not exist ".venv" (
    python -m venv .venv || exit /b 1
)
call .venv\Scripts\activate.bat || exit /b 1

echo.
echo [3/6] Instalando dependencias...
python -m pip install --upgrade pip >NUL
python -m pip install -r requirements-dev.txt || exit /b 1
python -m pip install -e . || exit /b 1

echo.
echo [4/6] Rodando os testes...
python -m pytest -q
if errorlevel 1 (
    echo ERRO: os testes falharam. Build abortado.
    exit /b 1
)

echo.
echo [5/6] Smoke test headless...
python -m bodydash.tools.smoke
if errorlevel 1 (
    echo ERRO: smoke test falhou. Build abortado.
    exit /b 1
)

echo.
echo [6/6] Empacotando com PyInstaller...
if exist "dist\BodyDash" rmdir /s /q "dist\BodyDash"
if exist "build\pyinstaller" rmdir /s /q "build\pyinstaller"
pyinstaller --noconfirm --clean --workpath build\pyinstaller --distpath dist build\bodydash.spec || exit /b 1

echo.
echo ===================================================================
echo  Build concluido: dist\BodyDash\BodyDash.exe
echo ===================================================================
endlocal
