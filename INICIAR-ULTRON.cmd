@echo off
if defined ULTRON_HIDDEN_LAUNCH goto :START
setlocal
set "ULTRON_LAUNCH_ARGS=%*"
start "" wscript.exe "%~dp0INICIAR-ULTRON.vbs"
exit /b
:START
setlocal EnableDelayedExpansion
chcp 65001 >nul 2>&1
cd /d "%~dp0"

echo.
echo ========================================================================
echo   ULTRON Neural v2.8.1 - Assistente de IA Desktop
echo   Repositorio: https://github.com/JonesMoraes/ultron-neural
echo ========================================================================
echo.
echo   Requisitos do Sistema:
echo   - Python 3.12 ou superior (64-bit)
echo   - Node.js (para compilar a interface grafica)
echo   - Google Chrome, Microsoft Edge ou Brave
echo   - Chave de API Google Gemini (gratuita em https://aistudio.google.com)
echo.
echo ========================================================================
echo   Verificando ambiente e iniciando automaticamente...
echo ========================================================================
echo.

REM ------------------------------------------------------------
REM 0. Cria/atualiza atalho na Area de Trabalho com o icone do projeto
REM ------------------------------------------------------------
set "ULTRON_SHORTCUT_TARGET=%~f0"
set "ULTRON_SHORTCUT_ICON=%~dp0frontend\public\jinx-icons\01.ico"
set "ULTRON_SHORTCUT_DIR=%~dp0"
powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -Command "$shortcutPath = Join-Path ([Environment]::GetFolderPath('Desktop')) 'ULTRON Neural.lnk'; $shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($shortcutPath); $shortcut.TargetPath = $env:ULTRON_SHORTCUT_TARGET; $shortcut.WorkingDirectory = $env:ULTRON_SHORTCUT_DIR; $shortcut.IconLocation = $env:ULTRON_SHORTCUT_ICON + ',0'; $shortcut.Description = 'Iniciar ULTRON Neural'; $shortcut.Save()" >nul 2>&1
if not errorlevel 1 (
    echo [OK] Atalho ULTRON Neural criado/atualizado na Area de Trabalho.
) else (
    echo [AVISO] Nao foi possivel criar o atalho na Area de Trabalho.
)

REM ------------------------------------------------------------
REM 1. Detecta Python disponivel no sistema
REM ------------------------------------------------------------
set "PYTHON_RUN="

python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) and sys.maxsize > 2**32 else 1)" >nul 2>&1
if not errorlevel 1 (
    set "PYTHON_RUN=python"
    goto :PYTHON_OK
)

py -3.12 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) and sys.maxsize > 2**32 else 1)" >nul 2>&1
if not errorlevel 1 (
    set "PYTHON_RUN=py -3.12"
    goto :PYTHON_OK
)

if exist "%LocalAppData%\Programs\Python\Python312\python.exe" (
    set "PYTHON_RUN="%LocalAppData%\Programs\Python\Python312\python.exe""
    goto :PYTHON_OK
)
if exist "C:\Program Files\Python312\python.exe" (
    set "PYTHON_RUN="C:\Program Files\Python312\python.exe""
    goto :PYTHON_OK
)

if not defined PYTHON_RUN (
    echo.
    echo [INFO] Python nao encontrado. Tentando instalar Python 3.12 automaticamente via winget...
    echo [INFO] Isso pode demorar alguns minutos. Aguarde a instalacao terminar.
    winget install --exact --id Python.Python.3.12 --source winget --accept-package-agreements --accept-source-agreements
    if exist "%LocalAppData%\Programs\Python\Python312\python.exe" (
        set "PYTHON_RUN="%LocalAppData%\Programs\Python\Python312\python.exe""
    ) else if exist "C:\Program Files\Python312\python.exe" (
        set "PYTHON_RUN="C:\Program Files\Python312\python.exe""
    ) else (
        py -3.12 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) and sys.maxsize > 2**32 else 1)" >nul 2>&1
        if !errorlevel! equ 0 set "PYTHON_RUN=py -3.12"
    )
)

if not defined PYTHON_RUN (
    echo.
    echo [ERRO] Python nao encontrado e nao foi possivel instalar automaticamente.
    echo   Instale manualmente: https://python.org
    echo.
    rem O iniciador informa o erro.
    exit /b 1
)

:PYTHON_OK
echo [OK] Python: !PYTHON_RUN!
REM ------------------------------------------------------------
REM 2. Cria ambiente virtual (.venv) se nao existir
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
    rem O iniciador informa o erro.
    exit /b 2
)
echo [OK] .venv criado.

:VENV_OK
set "VENV_PY=%~dp0.venv\Scripts\python.exe"

REM ------------------------------------------------------------
REM 3. Instala dependencias Python (requirements.txt)
REM ------------------------------------------------------------
echo.
echo ========================================================================
echo   Instalando dependencias Python...
echo ========================================================================
"!VENV_PY!" -m pip install --upgrade pip >nul 2>&1
if errorlevel 1 (
    echo.
    echo [ERRO] Falha ao atualizar o pip do ambiente virtual.
    exit /b 2
)
if exist "%~dp0requirements.txt" (
    "!VENV_PY!" -m pip install -r "%~dp0requirements.txt"
    if !errorlevel! neq 0 (
        echo.
        echo [ERRO] Falha ao instalar dependencias Python de requirements.txt.
        exit /b 2
    )
) else (
    echo.
    echo [ERRO] requirements.txt nao encontrado.
    exit /b 2
)
echo [OK] Dependencias Python instaladas.

REM ------------------------------------------------------------
REM 4. Detecta Node.js e compila o frontend
REM ------------------------------------------------------------
echo.
echo ========================================================================
echo   Verificando Node.js para compilar a interface...
echo ========================================================================
REM Um shim quebrado pode aparecer no PATH; valide os dois executaveis.
call node --version >nul 2>&1
set "NODE_OK=!errorlevel!"
if !NODE_OK! equ 0 (
    call npm --version >nul 2>&1
    set "NODE_OK=!errorlevel!"
)
if !NODE_OK! neq 0 (
    echo.
    echo [INFO] Node.js nao encontrado. Tentando instalar automaticamente via winget...
    echo [INFO] Isso pode demorar alguns minutos. Aguarde a instalacao terminar.
    winget install --exact --id OpenJS.NodeJS.LTS --source winget --accept-package-agreements --accept-source-agreements
    REM O winget pode nao atualizar o PATH deste processo; priorize instalacoes padrao.
    if exist "%ProgramFiles%\nodejs\node.exe" set "PATH=%ProgramFiles%\nodejs;%PATH%"
    if exist "%LocalAppData%\Programs\nodejs\node.exe" set "PATH=%LocalAppData%\Programs\nodejs;%PATH%"
    call node --version >nul 2>&1
    set "NODE_OK=!errorlevel!"
    if !NODE_OK! equ 0 (
        call npm --version >nul 2>&1
        set "NODE_OK=!errorlevel!"
    )
)

if !NODE_OK! neq 0 (
    echo.
    echo [ERRO] Node.js/npm nao funcionou apos a instalacao automatica.
    echo   Instale ou repare Node.js LTS em https://nodejs.org e tente novamente.
    rem O iniciador informa o erro.
    exit /b 3
)

echo.
echo ========================================================================
echo   Instalando dependencias da interface (frontend)...
echo ========================================================================
cd /d "%~dp0frontend"
call npm install --no-audit --no-fund
if errorlevel 1 (
    echo.
    echo [ERRO] Falha ao instalar/verificar dependencias Node.js.
    exit /b 4
)
echo [OK] Dependencias do frontend instaladas.

echo.
echo ========================================================================
echo   Compilando interface (frontend) - isso pode demorar alguns minutos...
echo ========================================================================
call npm run build
if errorlevel 1 (
    echo.
    echo [ERRO] Falha ao compilar o frontend com npm run build.
    rem O iniciador informa o erro.
    exit /b 4
)
cd /d "%~dp0"
echo [OK] Interface compilada.

:FRONTEND_OK
if not exist "%~dp0frontend\dist\index.html" (
    echo.
    echo [AVISO] frontend/dist/index.html nao encontrado apos build.
    echo   O ULTRON ainda tentara iniciar, mas a interface pode nao carregar.
)

REM ------------------------------------------------------------
REM 5. Verifica navegador Chromium (Chrome / Edge / Brave) e instala se necessario
REM ------------------------------------------------------------
set "BROWSER_FOUND="
if exist "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" set "BROWSER_FOUND=Microsoft Edge"
if exist "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe" set "BROWSER_FOUND=Microsoft Edge"
if exist "%LocalAppData%\Microsoft\Edge\Application\msedge.exe" set "BROWSER_FOUND=Microsoft Edge"
if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" set "BROWSER_FOUND=Google Chrome"
if exist "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" set "BROWSER_FOUND=Google Chrome"
if exist "%LocalAppData%\Google\Chrome\Application\chrome.exe" set "BROWSER_FOUND=Google Chrome"
if exist "%ProgramFiles%\BraveSoftware\Brave-Browser\Application\brave.exe" set "BROWSER_FOUND=Brave Browser"

if not defined BROWSER_FOUND (
    echo.
    echo [INFO] Nenhum navegador Chromium encontrado. Tentando instalar Microsoft Edge automaticamente via winget...
    echo [INFO] Isso pode demorar alguns minutos. Aguarde a instalacao terminar.
    winget install --id Microsoft.Edge --source winget --accept-package-agreements --accept-source-agreements
    if not errorlevel 1 (
        if exist "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe" (
            set "BROWSER_FOUND=Microsoft Edge"
        )
    )
)

if not defined BROWSER_FOUND (
    echo.
    echo [AVISO] Nenhum navegador Chromium encontrado/instalado.
    echo   O ULTRON podera iniciar, mas a interface grafica pode nao carregar.
    echo   Instale o Chrome, Edge ou Brave manualmente.
)

REM ------------------------------------------------------------
REM 6. Inicia o ULTRON com elo_desktop_app.py
REM ------------------------------------------------------------
:RUN_APP
echo.
echo ========================================================================
echo   [ULTRON Neural v2.8.1] Iniciando Aplicativo Desktop...
echo ========================================================================
echo.
echo   Executando: elo_desktop_app.py
echo   Janela dedicada do navegador sera aberta automaticamente.
echo   Pressione Ctrl+C para encerrar o servidor.
echo ========================================================================
echo.

"%VENV_PY%" "%~dp0elo_desktop_app.py" %*
exit /b !errorlevel!
