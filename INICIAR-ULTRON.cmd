@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"
if not defined ELO_DATA_DIR set "ELO_DATA_DIR=%LOCALAPPDATA%\ULTRON-Neural-Recuperado"

echo.
echo ========================================================================
echo   ULTRON Neural v2.8.1 - Inicializador Automático
echo ========================================================================
echo.

REM ------------------------------------------------------------
REM 1. Detecta Python disponível no sistema
REM ------------------------------------------------------------
set "PYTHON_RUN="

python --version >nul 2>&1
if %errorlevel% equ 0 (
    set "PYTHON_RUN=python"
    goto :PYTHON_OK
)

py -3.12 --version >nul 2>&1
if %errorlevel% equ 0 (
    set "PYTHON_RUN=py -3.12"
    goto :PYTHON_OK
)

py -3.11 --version >nul 2>&1
if %errorlevel% equ 0 (
    set "PYTHON_RUN=py -3.11"
    goto :PYTHON_OK
)

py -3 --version >nul 2>&1
if %errorlevel% equ 0 (
    set "PYTHON_RUN=py -3"
    goto :PYTHON_OK
)

if exist "%LocalAppData%\Programs\Python\Python312\python.exe" (
    set "PYTHON_RUN=%LocalAppData%\Programs\Python\Python312\python.exe"
    goto :PYTHON_OK
)
if exist "%LocalAppData%\Programs\Python\Python311\python.exe" (
    set "PYTHON_RUN=%LocalAppData%\Programs\Python\Python311\python.exe"
    goto :PYTHON_OK
)
if exist "C:\Program Files\Python312\python.exe" (
    set "PYTHON_RUN=C:\Program Files\Python312\python.exe"
    goto :PYTHON_OK
)
if exist "C:\Program Files\Python311\python.exe" (
    set "PYTHON_RUN=C:\Program Files\Python311\python.exe"
    goto :PYTHON_OK
)

echo.
echo [ERRO] Python não encontrado. Instale Python 3.11 ou 3.12 em https://python.org
echo.
pause
exit /b 1

:PYTHON_OK
echo [OK] Python: !PYTHON_RUN!

REM ------------------------------------------------------------
REM 2. Cria ambiente virtual (.venv) se não existir
REM ------------------------------------------------------------
if exist "%~dp0.venv\Scripts\python.exe" goto :VENV_OK

echo.
echo ========================================================================
echo   Criando ambiente virtual (.venv)...
echo ========================================================================
!PYTHON_RUN! -m venv "%~dp0.venv"
if not exist "%~dp0.venv\Scripts\python.exe" (
    echo.
    echo [ERRO] Falha ao criar .venv
    pause
    exit /b 2
)
echo [OK] .venv criado.

:VENV_OK
set "VENV_PY=%~dp0.venv\Scripts\python.exe"

REM ------------------------------------------------------------
REM 3. Instala dependências Python (requirements.txt)
REM ------------------------------------------------------------
echo.
echo ========================================================================
echo   Instalando dependências Python...
echo ========================================================================
!VENV_PY! -m pip install --upgrade pip >nul 2>&1
if exist "%~dp0requirements.txt" (
    !VENV_PY! -m pip install -r "%~dp0requirements.txt"
) else (
    echo [AVISO] requirements.txt não encontrado, pulando instalação de pacotes.
)
echo [OK] Dependências Python instaladas.

REM ------------------------------------------------------------
REM 4. Detecta Node.js e compila o frontend
REM ------------------------------------------------------------
echo.
echo ========================================================================
echo   Verificando Node.js para compilar a interface...
echo ========================================================================
where npm >nul 2>&1
if %errorlevel% equ 0 (
    echo [OK] Node.js / npm encontrado.
) else (
    echo.
    echo [ERRO] Node.js não encontrado. Instale em https://nodejs.org
    pause
    exit /b 3
)

if exist "%~dp0frontend\dist\index.html" goto :FRONTEND_OK

echo.
echo ========================================================================
echo   Compilando interface (frontend) - isso pode demorar alguns minutos...
echo ========================================================================
cd /d "%~dp0frontend"
npm install >nul 2>&1
if %errorlevel% neq 0 (
    echo [AVISO] npm install encontrou avisos (continuando...)
)
npm run build
if %errorlevel% neq 0 (
    echo.
    echo [ERRO] Falha ao compilar o frontend (npm run build).
    pause
    exit /b 4
)
cd /d "%~dp0"
echo [OK] Interface compilada.

:FRONTEND_OK
if not exist "%~dp0frontend\dist\index.html" (
    echo.
    echo [AVISO] frontend/dist/index.html não encontrado após build.
    echo   O ULTRON ainda tentará iniciar, mas a interface pode não carregar.
)

REM ------------------------------------------------------------
REM 5. Inicia o ULTRON com elo_desktop_app.py
REM ------------------------------------------------------------
:RUN_APP
echo.
echo ========================================================================
echo   [ULTRON Neural v2.8.1] Iniciando Aplicativo Desktop...
echo ========================================================================
echo.
echo   Executando: elo_desktop_app.py
echo   Janela dedicada do navegador será aberta automaticamente.
echo   Pressione Ctrl+C para encerrar o servidor.
echo ========================================================================
echo.

"%VENV_PY%" "%~dp0elo_desktop_app.py" %*
echo.
echo Servidor finalizado.
pause