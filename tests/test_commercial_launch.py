import importlib.util
import http.server
import io
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

APP = Path(__file__).resolve().parents[1]


class LaunchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='kit áudios ')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        dist = self.root / 'frontend' / 'dist'
        dist.mkdir(parents=True)
        (dist / 'index.html').write_text('<p>UI fixture</p>', encoding='utf-8')
        spec = importlib.util.spec_from_file_location('launch_support', APP / 'launch_support.py')
        self.assertTrue((APP / 'launch_support.py').exists(), 'Preflight comercial ainda ausente')
        self.launch = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.launch)

    def test_missing_frontend_gives_build_instruction_without_raw_paths(self):
        (self.root / 'frontend/dist/index.html').unlink()
        result = self.launch.preflight(self.root, [0, 0, 0], check_dependencies=False)
        self.assertTrue(any('npm run build' in item for item in result))
        self.assertFalse(any(str(self.root) in item for item in result))

    def test_missing_dependency_names_install_command_without_exception_payload(self):
        with patch.object(self.launch.importlib.util, 'find_spec', side_effect=ModuleNotFoundError('private-path')):
            result = self.launch.dependency_problems()
        self.assertTrue(any('pip install' in item for item in result))
        self.assertFalse(any('private-path' in item for item in result))

    def test_occupied_port_is_reported_and_existing_listener_survives(self):
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            listener.listen()
            port = listener.getsockname()[1]
            result = self.launch.preflight(self.root, [port], check_dependencies=False)
            self.assertTrue(any(str(port) in item and 'ocupada' in item for item in result))
            with socket.create_connection(('127.0.0.1', port), timeout=1):
                pass

    def test_invalid_or_duplicate_ports_are_rejected(self):
        for ports in ([-1], [65536], [True], [12345, 12345]):
            self.assertTrue(self.launch.preflight(self.root, ports, check_dependencies=False))

    def test_clean_install_does_not_require_key_or_create_user_config(self):
        self.assertEqual(self.launch.preflight(self.root, [0, 0, 0], check_dependencies=False), [])
        self.assertFalse((self.root / 'config.json').exists())

    def test_startup_timeout_is_not_reported_as_success(self):
        self.assertFalse(self.launch.wait_ready([0], timeout=0.02))

    def probe_server(self, response_status):
        requests = []
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                requests.append(self.path)
                self.send_response(response_status)
                self.end_headers()
            def log_message(self, *args):
                pass
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        def cleanup():
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)
        self.addCleanup(cleanup)
        return server.server_port, requests

    def test_probe_checks_expected_denial_without_opening_live_session(self):
        port, requests = self.probe_server(403)
        self.assertTrue(self.launch.wait_ready([port], timeout=0.2))
        self.assertEqual(requests, ['/'], 'Probe must send valid HTTP, not a bare TCP disconnect')

    def test_unrelated_listener_is_not_a_healthy_websocket_service(self):
        port, _ = self.probe_server(200)
        self.assertFalse(self.launch.wait_ready([port], timeout=0.2))

    def test_check_mode_exits_without_starting_backend(self):
        spec = importlib.util.spec_from_file_location('commercial_entry', APP / 'web_gemini_server.py')
        entry = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {'launch_support': self.launch}):
            spec.loader.exec_module(entry)
        output = io.StringIO()
        with (
            patch.object(entry, 'preflight', return_value=[]),
            patch('sys.stdout', output),
            patch.object(entry, '_enable_crash_diagnostics') as crash_diagnostics,
        ):
            result = entry.main(['--check'])
        crash_diagnostics.assert_not_called()
        self.assertEqual(result, 0)
        self.assertIn('Verificação local', output.getvalue())
        self.assertNotIn('3000', output.getvalue())

    def test_desktop_app_browser_args_and_cleanup_isolate_and_terminate_only_app_profile(self):
        import elo_desktop_app
        profile_dir = self.root / 'EloCommercial' / 'app_profile'
        args = elo_desktop_app.build_browser_launch_args(
            'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
            'http://127.0.0.1:13000',
            profile_dir,
        )
        self.assertIn('--disable-background-mode', args)
        self.assertIn('--disable-background-networking', args)
        self.assertIn('--disable-extensions', args)
        self.assertIn('--new-window', args)
        self.assertIn('--app-id=EloNeuralApp', args)
        self.assertIn('--class=EloNeuralApp', args)
        self.assertIn('--disable-features=BackgroundMode', args)
        self.assertIn(f'--user-data-dir={profile_dir}', args)

        terminated = []

        class FakeProc:
            def __init__(self, pid, cmdline, name='chrome.exe'):
                self.pid = pid
                self.info = {'pid': pid, 'name': name, 'cmdline': cmdline}

            def terminate(self):
                terminated.append(('terminate', self.pid))

            def kill(self):
                terminated.append(('kill', self.pid))

            def net_connections(self, kind='inet'):
                return []

        app_proc = FakeProc(101, ['chrome.exe', f'--user-data-dir={profile_dir}', '--type=renderer'])
        user_proc = FakeProc(202, ['chrome.exe', '--user-data-dir=C:\\Users\\Test\\User Data'])

        with patch('psutil.process_iter', return_value=[app_proc, user_proc]), \
             patch('psutil.wait_procs', return_value=([], [])):
            count = elo_desktop_app.terminate_profile_browser_processes(profile_dir)

        self.assertEqual(count, 1)
        self.assertIn(('terminate', 101), terminated)
        self.assertNotIn(('terminate', 202), terminated)

    def test_takeover_existing_instances_cuts_old_elo_procs_and_frees_runtime(self):
        import elo_desktop_app
        pid_file = self.root / 'elo_runtime.pid'
        pid_file.write_text('555', encoding='utf-8')

        terminated = []

        class FakeProc:
            def __init__(self, pid, name, cmdline):
                self.pid = pid
                self.info = {'pid': pid, 'name': name, 'cmdline': cmdline}

            def terminate(self):
                terminated.append(('terminate', self.pid))

            def kill(self):
                terminated.append(('kill', self.pid))

            def net_connections(self, kind='inet'):
                return []

        stale_elo = FakeProc(555, 'elo.exe', ['C:\\Programs\\Elo\\Elo.exe'])
        other_elo = FakeProc(777, 'python.exe', ['python', 'elo_desktop_app.py'])
        browser_user = FakeProc(888, 'msedge.exe', ['msedge.exe', 'https://google.com'])
        current_proc = FakeProc(999, 'elo.exe', ['C:\\Programs\\Elo\\Elo.exe'])

        with patch('psutil.process_iter', return_value=[stale_elo, other_elo, browser_user, current_proc]), \
             patch('psutil.wait_procs', return_value=([], [])), \
             patch.object(elo_desktop_app, 'get_pid_file_path', return_value=pid_file):
            count = elo_desktop_app.takeover_existing_instances(current_pid=999, ports=[13000, 18765, 18766])

        self.assertEqual(count, 2)
        self.assertIn(('terminate', 555), terminated)
        self.assertIn(('terminate', 777), terminated)
        self.assertNotIn(('terminate', 888), terminated)
        self.assertNotIn(('terminate', 999), terminated)
        self.assertEqual(pid_file.read_text(encoding='utf-8').strip(), '999')

    def test_init_job_object_succeeds_on_windows(self):
        import elo_desktop_app
        if os.name == 'nt':
            result = elo_desktop_app.init_job_object()
            self.assertTrue(result)

    def test_ws_server_auto_shutdown_after_client_close_beacon_respects_reload_grace(self):
        import ws_server
        with patch.object(ws_server, "_clients", set()), patch.object(ws_server.time, "monotonic", return_value=100.0) as clock:
            ws_server.reset_client_lifecycle_state()
            self.assertFalse(ws_server.should_auto_shutdown(grace_seconds=0.05))
            ws_server.record_client_closed()
            self.assertFalse(ws_server.should_auto_shutdown(grace_seconds=5.0))
            clock.return_value += 0.06
            self.assertTrue(ws_server.should_auto_shutdown(grace_seconds=0.05))

    def test_overlay_does_not_respawn_frozen_executable(self):
        overlay_path = APP / 'tools' / 'computer-use' / 'overlay.py'
        spec = importlib.util.spec_from_file_location('computer_use_overlay', overlay_path)
        overlay = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(overlay)

        with patch.object(overlay.sys, 'frozen', True, create=True), \
             patch.object(overlay.subprocess, 'Popen') as popen_frozen:
            overlay.trigger_screen_aura(duration=0.1, x=10, y=10)
        self.assertEqual(popen_frozen.call_count, 0, 'Frozen build must never respawn sys.executable as overlay')

        with patch.object(overlay.sys, 'frozen', False, create=True), \
             patch.object(overlay.os.path, 'exists', return_value=True), \
             patch.object(overlay.subprocess, 'Popen') as popen_dev:
            overlay.trigger_screen_aura(duration=0.1, x=10, y=10)
        self.assertEqual(popen_dev.call_count, 1)

    def test_elo_spec_bundles_tools_directory(self):
        spec_text = (APP / 'ultron.spec').read_text(encoding='utf-8')
        self.assertIn("'tools'", spec_text)

    def test_elo_spec_trims_mupdf_devel_headers_while_keeping_pdf_engines(self):
        spec_text = (APP / 'ultron.spec').read_text(encoding='utf-8')
        self.assertIn('mupdf-devel', spec_text)
        for pkg in ('fitz', 'pymupdf', 'pypdf', 'pypdfium2'):
            self.assertIn(pkg, spec_text)

    def test_resolve_available_ports_picks_free_ports_when_defaults_occupied(self):
        import elo_desktop_app
        s1, s2, s3 = socket.socket(), socket.socket(), socket.socket()
        try:
            for s in (s1, s2, s3):
                s.bind(('127.0.0.1', 0))
                s.listen(1)
            p_http = s1.getsockname()[1]
            p_ws = s2.getsockname()[1]
            p_live = s3.getsockname()[1]
            r_http, r_ws, r_live = elo_desktop_app.resolve_available_ports(p_http, p_ws, p_live)
            self.assertNotIn(r_http, (p_http, p_ws, p_live))
            self.assertNotIn(r_ws, (p_http, p_ws, p_live))
            self.assertNotIn(r_live, (p_http, p_ws, p_live))
            self.assertEqual(len({r_http, r_ws, r_live}), 3)
        finally:
            for s in (s1, s2, s3):
                s.close()

    def test_frontend_offline_fonts_and_dynamic_ws_port_support(self):
        html = (APP / 'frontend' / 'index.html').read_text(encoding='utf-8')
        self.assertNotIn('fonts.googleapis.com', html)
        self.assertNotIn('fonts.gstatic.com', html)
        main_ts = (APP / 'frontend' / 'src' / 'main.ts').read_text(encoding='utf-8')
        self.assertIn('ws_port', main_ts)
        self.assertIn('live_port', main_ts)
        style_css = (APP / 'frontend' / 'src' / 'style.css').read_text(encoding='utf-8')
        self.assertIn('Segoe Print', style_css)


