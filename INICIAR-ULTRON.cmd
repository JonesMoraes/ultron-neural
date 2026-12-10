@echo off
if /i "%~1"=="--reinstalar" goto :START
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
echo   - Node.js 22 ou superior (para compilar a interface grafica)
echo   - Google Chrome, Microsoft Edge ou Brave
echo   - Chave de API Google Gemini (gratuita em https://aistudio.google.com)
echo.
echo ========================================================================
echo   Verificando ambiente e iniciando automaticamente...
echo ========================================================================
echo.

set "INSTALL_STAMP=%~dp0.venv\.ultron-install-complete"
set "CLEAN_INSTALL="
if not exist "%INSTALL_STAMP%" set "CLEAN_INSTALL=1"
if /i "%~1"=="--reinstalar" set "CLEAN_INSTALL=1"
if defined CLEAN_INSTALL (
    echo [INFO] Removendo a instalacao anterior e os arquivos gerados do projeto...
    powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\Preparar-Instalacao-ULTRON.ps1"
    if errorlevel 1 exit /b 5
)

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
set "INSTALL_DEPS="
set "PENDING_STAMP=%~dp0.venv\.ultron-install-pending"
"!VENV_PY!" -c "import hashlib,pathlib; files=('requirements.txt','requirements-lock-windows.txt','frontend/package-lock.json','frontend/package.json','tools/browser-agent/package-lock.json','tools/browser-agent/package.json','INICIAR-ULTRON.cmd'); print(hashlib.sha256(b''.join(pathlib.Path(p).read_bytes() for p in files)).hexdigest())" >"!PENDING_STAMP!"
if errorlevel 1 exit /b 2
set "INSTALL_HASH="
set "PREVIOUS_HASH="
set /p "INSTALL_HASH="<"!PENDING_STAMP!"
if not defined INSTALL_HASH exit /b 2
if exist "!INSTALL_STAMP!" set /p "PREVIOUS_HASH="<"!INSTALL_STAMP!"
if not "!PREVIOUS_HASH!"=="!INSTALL_HASH!" set "INSTALL_DEPS=1"
if not exist "%~dp0frontend\node_modules\.bin\vite.cmd" set "INSTALL_DEPS=1"
if not exist "%~dp0tools\browser-agent\node_modules\ws\package.json" set "INSTALL_DEPS=1"
if not defined INSTALL_DEPS goto :PY_DEPS_OK

REM ------------------------------------------------------------
REM 3. Instala dependencias Python (requirements.txt)
REM ------------------------------------------------------------
echo.
echo ========================================================================
echo   Instalando dependencias Python...
echo ========================================================================
"!VENV_PY!" -c "import sys; raise SystemExit(sys.version_info[:2] != (3, 12))"
if not errorlevel 1 (
    "!VENV_PY!" -m pip install -r "%~dp0requirements.txt" -c "%~dp0requirements-lock-windows.txt"
) else (
    "!VENV_PY!" -m pip install -r "%~dp0requirements.txt"
)
if errorlevel 1 exit /b 2

REM dlib-bin fornece o modulo dlib com wheel para Windows.
"!VENV_PY!" -m pip install --only-binary=dlib-bin dlib-bin
if errorlevel 1 exit /b 2
"!VENV_PY!" -m pip install face-recognition-models Click numpy
if errorlevel 1 exit /b 2
"!VENV_PY!" -m pip install --no-deps face-recognition
if errorlevel 1 exit /b 2
"!VENV_PY!" -c "from elo_face_db import detect_faces; import numpy; detect_faces(numpy.zeros((32,32,3), dtype=numpy.uint8))"
if errorlevel 1 exit /b 2
echo [OK] Dependencias Python instaladas.

:PY_DEPS_OK
REM ------------------------------------------------------------
REM 4. Detecta Node.js e compila o frontend
REM ------------------------------------------------------------
echo.
echo ========================================================================
echo   Verificando Node.js para compilar a interface...
echo ========================================================================
REM Um shim quebrado pode aparecer no PATH; valide os dois executaveis.
node -e "process.exit(Number(process.versions.node.split('.')[0]) < 22 ? 1 : 0)" >nul 2>&1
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
    if exist "%ProgramFiles%\nodejs\node.exe" set "PATH=%ProgramFiles%\nodejs;!PATH!"
    if exist "%LocalAppData%\Programs\nodejs\node.exe" set "PATH=%LocalAppData%\Programs\nodejs;!PATH!"
    node -e "process.exit(Number(process.versions.node.split('.')[0]) < 22 ? 1 : 0)" >nul 2>&1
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
if not defined INSTALL_DEPS goto :BUILD_FRONTEND
call npm --prefix "%~dp0tools\browser-agent" ci --no-audit --no-fund
if errorlevel 1 exit /b 4
cd /d "%~dp0frontend"
call npm ci --no-audit --no-fund
if errorlevel 1 (
    echo.
    echo [ERRO] Falha ao instalar/verificar dependencias Node.js.
    exit /b 4
)
echo [OK] Dependencias do frontend instaladas.

:BUILD_FRONTEND
cd /d "%~dp0frontend"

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
    echo [ERRO] frontend/dist/index.html nao encontrado apos build.
    exit /b 4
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
    winget install --exact --id Microsoft.Edge --source winget --accept-package-agreements --accept-source-agreements
    if not errorlevel 1 (
        if exist "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" set "BROWSER_FOUND=Microsoft Edge"
        if exist "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe" set "BROWSER_FOUND=Microsoft Edge"
        if exist "%LocalAppData%\Microsoft\Edge\Application\msedge.exe" set "BROWSER_FOUND=Microsoft Edge"
    )
)

if not defined BROWSER_FOUND (
    echo.
    echo [ERRO] Nenhum navegador Chromium encontrado apos a tentativa de instalacao.
    exit /b 3
)

if exist "%LocalAppData%\Microsoft\WinGet\Links" set "PATH=%LocalAppData%\Microsoft\WinGet\Links;!PATH!"
REM Cloudflare Quick Tunnel para acesso remoto. O modo local funciona sem tunel.
if defined INSTALL_DEPS (
    "!VENV_PY!" -c "import remote_access; raise SystemExit(not remote_access.find_cloudflared())"
    if errorlevel 1 (
        winget install --exact --id Cloudflare.cloudflared --source winget --accept-package-agreements --accept-source-agreements
        if errorlevel 1 echo [AVISO] Cloudflared indisponivel. O acesso remoto por este tunel requer instalacao separada.
    )
    move /y "!PENDING_STAMP!" "!INSTALL_STAMP!" >nul
    if errorlevel 1 exit /b 2
) else (
    del /q "!PENDING_STAMP!" >nul 2>&1
)
if exist "%LocalAppData%\Microsoft\WinGet\Links" set "PATH=%LocalAppData%\Microsoft\WinGet\Links;!PATH!"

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

if /i "%~1"=="--reinstalar" (
    "%VENV_PY%" "%~dp0elo_desktop_app.py"
) else (
    "%VENV_PY%" "%~dp0elo_desktop_app.py" %*
)
exit /b !errorlevel!
