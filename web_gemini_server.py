from __future__ import annotations

import argparse
import faulthandler
import os
from pathlib import Path
import sys
import time
from launch_support import preflight, wait_ready

_CRASH_LOG_HANDLE = None


def _enable_crash_diagnostics() -> None:
    global _CRASH_LOG_HANDLE
    try:
        if sys.stderr is not None:
            faulthandler.enable(file=sys.stderr, all_threads=True)
    except Exception:
        pass
    try:
        from commercial_paths import get_data_dir
        crash_log = get_data_dir() / "crash_trace.log"
        crash_log.parent.mkdir(parents=True, exist_ok=True)
        _CRASH_LOG_HANDLE = open(crash_log, "a", encoding="utf-8", buffering=1)
        faulthandler.enable(file=_CRASH_LOG_HANDLE, all_threads=True)
    except Exception:
        pass


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='ULTRON comercial — edição fonte local')
    parser.add_argument('--check', action='store_true', help='Verificar instalação sem iniciar serviços')
    parser.add_argument('--hide-launcher-console', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if sys.version_info < (3, 11):
        print('Use Python 3.11 ou superior; esta edição foi testada com Python 3.13.')
        return 2
    try:
        ports = [int(os.environ.get(name, default)) for name, default in
                 (('ELO_HTTP_PORT', '13000'), ('ELO_WS_PORT', '18765'), ('ELO_LIVE_PORT', '18766'))]
        if any(not 1 <= port <= 65535 for port in ports):
            raise ValueError()
    except ValueError:
        print('Porta inválida; configure números entre 1 e 65535.')
        return 2
    if ports[1:] != [18765, 18766]:
        print('O frontend atual exige ELO_WS_PORT=18765 e ELO_LIVE_PORT=18766. Remova os overrides dessas portas.')
        return 2
    root = Path(__file__).resolve().parent
    problems = preflight(root, ports)
    if problems:
        # Preserve the running instance and its windows if the local service is already active.
        try:
            import urllib.request
            import json
            req = urllib.request.Request(f"http://127.0.0.1:{ports[0]}/api/status")
            with urllib.request.urlopen(req, timeout=1.5) as r:
                if r.status == 200:
                    data = json.loads(r.read())
                    if isinstance(data, dict) and "state" in data:
                        url = f"http://127.0.0.1:{ports[0]}"
                        print("======================================================================")
                        print("  [ULTRON Neural] O assistente ja esta em execucao neste computador!")
                        print(f"  Interface Web: {url} ou http://localhost:{ports[0]}")
                        print("  Use a janela já aberta ou encerre a instância antes de reiniciar.")
                        print("======================================================================")
                        return 0 if not args.check else 2
        except Exception:
            pass

        for message in problems:
            print(message)
        return 2
    if args.check:
        print('Verificação local passou; serviços não iniciados. APIs e dispositivos não foram testados.')
        return 0
    _enable_crash_diagnostics()
    if not os.environ.get("ELO_NO_BROWSER"):
        from elo_desktop_app import main as run_desktop
        if args.hide_launcher_console:
            return run_desktop(ports=tuple(ports), hide_console=True)
        return run_desktop(ports=tuple(ports))

    # Do not inherit an unrelated application's frontend override.
    os.environ['ELO_DIST_DIR'] = str(root / 'frontend' / 'dist')
    try:
        import ws_server
        ws_server.start()
        if not wait_ready(ports, http_port=ports[0]):
            print('Falha na inicialização: serviços locais não responderam a tempo. Nenhum processo externo foi encerrado.')
            return 3
    except Exception:
        print('Falha na inicialização local. Confira dependências e portas; detalhes privados omitidos.')
        return 3
    url = f"http://127.0.0.1:{ports[0]}"
    print(f"Interface local disponível em {url} — configure sua chave nas configurações.")
    print("Use Ctrl+C para encerrar.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nEncerrado.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
