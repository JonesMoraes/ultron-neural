@echo off
setlocal EnableExtensions
cd /d "%~dp0"
if not defined ELO_DATA_DIR set "ELO_DATA_DIR=%LOCALAPPDATA%\ULTRON-Neural-Recuperado"

REM 1. Se o ambiente virtual (.venv) ja existir, vai direto para inicializacao
if exist "%~dp0.venv\Scripts\python.exe" goto :CHECK_FRONTEND

REM 2. Detecta se ha Python disponivel no sistema
set "PYTHON_RUN="

REM 2.1 Testa se 'python' direto no PATH funciona
python --version >nul 2>&1
if %errorlevel% equ 0 (
    set "PYTHON_RUN=python"
    goto :PYTHON_OK
)

REM 2.2 Testa se o inicializador 'py' do Windows encontra Python 3
py -3.11 --version >nul 2>&1
if %errorlevel% equ 0 (
    set "PYTHON_RUN=py -3.11"
    goto :PYTHON_OK
)
py -3.12 --version >nul 2>&1
if %errorlevel% equ 0 (
    set "PYTHON_RUN=py -3.12"
    goto :PYTHON_OK
)
py -3 --version >nul 2>&1
if %errorlevel% equ 0 (
    set "PYTHON_RUN=py -3"
    goto :PYTHON_OK
)

REM 2.3 Verifica caminhos padrao (caso o usuario tenha instalado sem marcar Add to PATH)
if exist "%LocalAppData%\Programs\Python\Python311\python.exe" (
    set PYTHON_RUN="%LocalAppData%\Programs\Python\Python311\python.exe"
    goto :PYTHON_OK
)
if exist "%LocalAppData%\Programs\Python\Python312\python.exe" (
    set PYTHON_RUN="%LocalAppData%\Programs\Python\Python312\python.exe"
    goto :PYTHON_OK
)
if exist "C:\Program Files\Python311\python.exe" (
    set PYTHON_RUN="C:\Program Files\Python311\python.exe"
    goto :PYTHON_OK
)
if exist "C:\Program Files\Python312\python.exe" (
    set PYTHON_RUN="C:\Program Files\Python312\python.exe"
    goto :PYTHON_OK
)

REM 3. Python nao encontrado: Oferece auto-instalacao ou orientacao manual
echo.
echo ======================================================================
echo   AVISO: PYTHON NAO ENCONTRADO NESTE COMPUTADOR
echo ======================================================================
echo.
echo   Para executar o ULTRON Neural a partir do codigo-fonte:
echo   E necessario ter o Python (3.11 ou 3.12 64-bit) no Windows.
echo.
echo   [1] Baixar e instalar Python 3.11 automaticamente agora (Recomendado)
echo   [2] Baixar manualmente pelo site oficial (python.org)
echo.
echo   DICA: Se preferir nao configurar ambiente de programacao,
echo   voce pode usar a versao executavel pronta (ULTRON.exe),
echo   que funciona direto sem precisar instalar o Python.
echo ======================================================================
echo.

set "OPCAO=1"
set /p "OPCAO=Escolha uma opcao [1 ou 2, padrao 1]: "

if "%OPCAO%"=="2" goto :MANUAL_INSTRUCTIONS

:AUTO_INSTALL_PYTHON
echo.
echo ======================================================================
echo   [ULTRON Neural] Baixando instalador oficial do Python 3.11 (64-bit)...
echo ======================================================================
echo.
set "PY_INSTALLER=%TEMP%\python-3.11.9-amd64.exe"
set "PY_URL=https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe"

where curl >nul 2>&1
if %errorlevel% equ 0 (
    curl -L -o "%PY_INSTALLER%" "%PY_URL%"
) else (
    powershell -Command "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; (New-Object Net.WebClient).DownloadFile('%PY_URL%', '%PY_INSTALLER%')"
)

if not exist "%PY_INSTALLER%" (
    echo.
    echo [!] Falha ao baixar o instalador oficial.
    echo     Por favor, baixe manualmente pelo site oficial.
    goto :MANUAL_INSTRUCTIONS
)

echo.
echo ======================================================================
echo   [ULTRON Neural] Instalando Python 3.11 em segundo plano...
echo ======================================================================
echo   Aguarde a barra de progresso da instalacao oficial...
echo.
start /wait "" "%PY_INSTALLER%" /passive InstallAllUsers=0 PrependPath=1 Include_test=0
del /f /q "%PY_INSTALLER%" >nul 2>&1

REM Detecta onde o instalador colocou o python
if exist "%LocalAppData%\Programs\Python\Python311\python.exe" (
    set PYTHON_RUN="%LocalAppData%\Programs\Python\Python311\python.exe"
    echo.
    echo [OK] Python 3.11 instalado e pronto para uso!
    goto :PYTHON_OK
)

py -3.11 --version >nul 2>&1
if %errorlevel% equ 0 (
    set "PYTHON_RUN=py -3.11"
    echo.
    echo [OK] Python 3.11 instalado e pronto para uso!
    goto :PYTHON_OK
)

python --version >nul 2>&1
if %errorlevel% equ 0 (
    set "PYTHON_RUN=python"
    echo.
    echo [OK] Python instalado e pronto para uso!
    goto :PYTHON_OK
)

echo.
echo ======================================================================
echo   Instalacao concluida! O Windows precisa atualizar as variaveis de ambiente.
echo   Por favor, feche esta janela e execute INICIAR-ULTRON.cmd novamente.
echo ======================================================================
echo.
pause
exit /b 0

:MANUAL_INSTRUCTIONS
echo.
echo ======================================================================
echo   INSTALACAO MANUAL DO PYTHON:
echo ======================================================================
echo.
echo   1. Baixe o instalador do Python (3.11 ou 3.12) em:
echo      https://www.python.org/downloads/
echo.
echo   2. ATENCAO NA PRIMEIRA TELA DO INSTALADOR:
echo      Marque obrigatoriamente a caixa:
echo      [x] Add python.exe to PATH
echo.
echo   3. Conclua a instalacao e execute INICIAR-ULTRON.cmd novamente.
echo.
echo ======================================================================
echo.
pause
exit /b 2

:PYTHON_OK
REM 4. Prepara o ambiente virtual (.venv) se ainda nao existir
if exist "%~dp0.venv\Scripts\python.exe" goto :CHECK_FRONTEND

echo.
echo ======================================================================
echo   [ULTRON Neural v2.8.1] Preparando ambiente local (.venv)...
echo ======================================================================
echo Criando ambiente virtual isolado...
%PYTHON_RUN% -m venv "%~dp0.venv"
if not exist "%~dp0.venv\Scripts\python.exe" goto :VENV_ERROR

echo Instalando dependencias necessarias (requirements.txt)...
"%~dp0.venv\Scripts\python.exe" -m pip install --upgrade pip
if exist "%~dp0requirements.txt" (
    "%~dp0.venv\Scripts\python.exe" -m pip install -r "%~dp0requirements.txt"
) else if exist "%~dp0requirements_gemini_text.txt" (
    "%~dp0.venv\Scripts\python.exe" -m pip install -r "%~dp0requirements_gemini_text.txt"
)
echo.
echo Ambiente configurado com sucesso!
echo.

:CHECK_FRONTEND
if exist "%~dp0frontend\dist\index.html" goto :RUN_APP
echo.
echo ======================================================================
echo   AVISO: Arquivos da interface (frontend\dist) nao encontrados.
echo ======================================================================
echo   Para compilar a interface:
echo   cd frontend
echo   npm install
echo   npm run build
echo ======================================================================
echo.
pause
exit /b 3

:VENV_ERROR
echo.
echo [!] Falha ao criar o ambiente virtual .venv.
echo     Verifique as permissoes de gravacao desta pasta.
echo.
pause
exit /b 2

:RUN_APP
echo.
echo ======================================================================
echo   [ULTRON Neural v2.8.1] Iniciando Servidor...
echo ======================================================================
echo.
echo   Interface Web Local:
echo   --^> http://localhost:13000
echo   --^> http://127.0.0.1:13000
echo.
echo   Portas de Streaming:
echo   --^> WebSocket Eventos: 18765
echo   --^> WebSocket Voz Live: 18766
echo.
echo   Abrindo navegador automaticamente...
echo   Pressione Ctrl+C para encerrar o servidor.
echo ======================================================================
echo.
"%~dp0.venv\Scripts\python.exe" "%~dp0web_gemini_server.py" %*
echo.
echo Servidor finalizado.
pause
