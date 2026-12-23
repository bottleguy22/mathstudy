@echo off
cd /d "%~dp0"
title Configurar Workspace Lean 4 + Mathlib

echo ========================================================
echo   Configuracao Opcional: Lean 4 + Mathlib Local
echo ========================================================
echo.
echo Requer: Git e Lean 4 (elan) instalados no Windows.
echo.

set "ELAN_BIN=%USERPROFILE%\.elan\bin"
set "PATH=%ELAN_BIN%;%PATH%"

where lake >nul 2>nul
if not "%errorlevel%"=="0" (
    echo [ERRO] Lean 4 (elan/lake) nao foi encontrado!
    echo.
    echo Para instalar o Lean 4 no Windows:
    echo 1. Abra o PowerShell e execute:
    echo    curl -O --location https://raw.githubusercontent.com/leanprover/elan/master/elan-init.ps1
    echo    powershell -ExecutionPolicy Bypass -File elan-init.ps1
    echo 2. Depois rode este arquivo novamente.
    echo.
    echo DICA: Voce NAO precisa disso para usar o app; ele ja tem o botao
    echo "Abrir no Lean 4 Web" que roda Lean 4 + Mathlib online!
    echo.
    pause
    exit /b 1
)

if exist "lean_workspace" (
    echo A pasta "lean_workspace" ja existe em: %CD%\lean_workspace
    pause
    exit /b 0
)

echo [1/2] Criando projeto Lean com Mathlib...
lake new lean_workspace math
if not "%errorlevel%"=="0" (
    echo [ERRO] Falha ao criar projeto Lean. Verifique se o Git esta instalado.
    pause
    exit /b 1
)

cd lean_workspace
echo [2/2] Baixando cache pre-compilado da Mathlib...
lake exe cache get
echo.
echo [SUCESSO] Workspace pronto em: %CD%
pause
