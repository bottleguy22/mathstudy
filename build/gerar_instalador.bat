@echo off
setlocal
cd /d "%~dp0\.."

echo ==================================================
echo   MathStudy Studio - Gerador de Instalador Windows
echo ==================================================

if not exist ".venv\Scripts\python.exe" (
    echo [ERRO] Ambiente virtual .venv nao encontrado na raiz do projeto.
    pause
    exit /b 1
)

echo.
echo [1/3] Verificando PyInstaller no .venv...
".venv\Scripts\python.exe" -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
    echo Instalando PyInstaller...
    ".venv\Scripts\python.exe" -m pip install pyinstaller
    if errorlevel 1 (
        echo [ERRO] Falha ao instalar PyInstaller.
        pause
        exit /b 1
    )
)

echo.
echo [2/3] Empacotando aplicativo com PyInstaller...
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --workpath "build\work" --distpath "dist" "build\mathstudy.spec"
if errorlevel 1 (
    echo [ERRO] Falha no empacotamento com PyInstaller.
    pause
    exit /b 1
)

echo.
echo [3/3] Compilando instalador com Inno Setup 6...
set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"

if "%ISCC%"=="" (
    echo [AVISO] Inno Setup 6 nao encontrado neste PC.
    echo O executavel portatil ja foi gerado em: dist\MathStudyStudio\MathStudyStudio.exe
    echo Instale o Inno Setup 6 em https://jrsoftware.org/isdl.php e rode este script novamente.
    pause
    exit /b 0
)

pushd "%~dp0"
"%ISCC%" "installer.iss"
set "ISCC_RESULT=%ERRORLEVEL%"
popd
if not "%ISCC_RESULT%"=="0" (
    echo [ERRO] Falha ao compilar o instalador no Inno Setup.
    pause
    exit /b 1
)

echo.
echo ==================================================
echo   CONCLUIDO! Instalador pronto em:
echo   dist\MathStudyStudio_Setup.exe
echo ==================================================
pause
