@echo off
setlocal EnableExtensions
cd /d "%~dp0"

echo.
echo ======================================================================
echo   [ULTRON Neural v2.8.1] Encerrando Servicos Locais...
echo ======================================================================
echo.

if exist "%~dp0.venv\Scripts\python.exe" (
    "%~dp0.venv\Scripts\python.exe" -c "import psutil; ports = [13000, 18765, 18766]; pids = set(); [pids.add(c.pid) for c in psutil.net_connections(kind='inet') if c.pid and c.laddr and c.laddr.port in ports]; [pids.add(p.pid) for p in psutil.process_iter(['pid', 'cmdline']) if any(m in ' '.join(p.info.get('cmdline') or []).lower() for m in ['web_gemini_server.py', 'elo_desktop_app.py', 'ws_server.py'])]; count = 0; [p.terminate() for p in [psutil.Process(pid) for pid in pids if psutil.pid_exists(pid)]]; print(f'Processos encerrados com sucesso: {len(pids)}') if pids else print('Nenhum processo ativo encontrado.')"
) else (
    REM Fallback nativo caso .venv nao exista
    powershell -Command "Get-NetTCPConnection -LocalPort 13000,18765,18766 -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique | ForEach-Object { Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue }"
    echo Servicos locais liberados.
)

echo.
echo ======================================================================
echo   Servicos do ULTRON Neural finalizados. Portas liberadas!
echo ======================================================================
echo.
pause
