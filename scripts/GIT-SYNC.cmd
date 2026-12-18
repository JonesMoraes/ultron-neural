@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0.."

:MENU
cls
echo.
echo ========================================================================
echo   ULTRON Neural v2.8.1 - Gerenciador Git
echo   Repositorio: https://github.com/JonesMoraes/ultron-neural.git
echo ========================================================================
echo.
echo   [1] Ver status do repositorio
echo   [2] Adicionar todos os arquivos e fazer commit
echo   [3] Fazer PUSH para o GitHub
echo   [4] Fazer PULL do GitHub
echo   [5] Ver ultimos commits
echo   [0] Sair
echo.
set /p "OPCAO=Escolha uma opcao: "

if "%OPCAO%"=="1" goto :STATUS
if "%OPCAO%"=="2" goto :COMMIT
if "%OPCAO%"=="3" goto :PUSH
if "%OPCAO%"=="4" goto :PULL
if "%OPCAO%"=="5" goto :LOG
if "%OPCAO%"=="0" goto :SAIR

echo Opcao invalida!
pause
goto :MENU

:STATUS
echo.
echo ========================================================================
echo   STATUS DO REPOSITORIO
echo ========================================================================
git status
echo.
pause
goto :MENU

:COMMIT
echo.
echo ========================================================================
echo   ADICIONAR E FAZER COMMIT
echo ========================================================================
git add .
echo.
set /p "MSG=Digite a mensagem do commit: "
if "%MSG%"=="" (
    echo.
    echo [AVISO] Mensagem vazia. Usando padrao.
    set "MSG=atualizacao do codigo fonte"
)
git commit -m "%MSG%"
echo.
pause
goto :MENU

:PUSH
echo.
echo ========================================================================
echo   FAZENDO PUSH PARA O GITHUB
echo ========================================================================
git push origin main
echo.
pause
goto :MENU

:PULL
echo.
echo ========================================================================
echo   FAZENDO PULL DO GITHUB
echo ========================================================================
git pull origin main
echo.
pause
goto :MENU

:LOG
echo.
echo ========================================================================
echo   ULTIMOS COMMITS
echo ========================================================================
git log --oneline -10
echo.
pause
goto :MENU

:SAIR
endlocal