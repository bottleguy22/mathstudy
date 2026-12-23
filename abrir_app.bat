@echo off
cd /d "%~dp0"
title MathStudy Studio v3 - Servidor Local

echo ========================================================
echo      MathStudy Studio v3 (Sem erro de DLL / Anaconda)
echo ========================================================
echo Pasta atual: %CD%
echo.

if not exist "main.py" goto :sem_main

set "PY_CMD="
python -c "import sys; print('Python encontrado:', sys.version.split()[0], '-', sys.executable)" 2>nul
if "%errorlevel%"=="0" set "PY_CMD=python"
if defined PY_CMD goto :py_ok

py -3 -c "import sys; print('Python Launcher encontrado:', sys.version.split()[0], '-', sys.executable)" 2>nul
if "%errorlevel%"=="0" set "PY_CMD=py -3"
if defined PY_CMD goto :py_ok

echo [ERRO] Nenhuma instalacao valida do Python 3 foi encontrada neste Windows!
echo Baixe em https://www.python.org/downloads/ marcando "Add python.exe to PATH".
goto :fim

:sem_main
echo [ERRO] O arquivo "main.py" nao foi encontrado nesta pasta!
echo Extraia todo o arquivo ZIP antes de clicar em abrir_app.bat.
goto :fim

:py_ok
echo.

if exist ".venv\Scripts\python.exe" goto :tem_venv

if exist ".venv" (
    echo [AVISO] Ambiente .venv anterior incompleto. Recriando...
    rmdir /s /q ".venv"
)

echo [1/3] Criando ambiente virtual isolado (.venv)...
%PY_CMD% -m venv .venv
if not "%errorlevel%"=="0" goto :erro_venv

:tem_venv
echo [2/3] Verificando bibliotecas leves (google-genai e markdown)...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if not "%errorlevel%"=="0" goto :erro_pip

echo.
echo [3/3] Iniciando MathStudy Studio v3...
echo (Mantenha esta janela aberta enquanto estiver usando o app)
echo.
".venv\Scripts\python.exe" main.py
if not "%errorlevel%"=="0" goto :erro_app

echo.
echo MathStudy Studio encerrado normalmente.
goto :fim

:erro_venv
echo [ERRO] Falha ao criar ambiente virtual .venv.
goto :fim

:erro_pip
echo [ERRO] Falha ao instalar dependencias. Verifique sua internet.
goto :fim

:erro_app
echo.
echo [ERRO] O servidor encerrou com erro. Veja os detalhes acima ou em log_erro.txt.

:fim
echo.
echo ========================================================
pause
