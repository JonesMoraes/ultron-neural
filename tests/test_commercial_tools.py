import importlib.util
import shutil
import os
from pathlib import Path
import sys
import tempfile
import unittest
import json
from unittest.mock import patch

from isolated_env import isolated_env

PWSH = shutil.which("pwsh")

APP = Path(os.environ.get('ELO_TEST_ROOT', str(Path(__file__).resolve().parents[1])))
sys.path.insert(0, str(APP))

class ToolTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        test_env = {'ELO_DATA_DIR': self.temp.name}
        self.env = isolated_env(test_env)
        self.env.start()
        self.assertTrue((APP / 'elo_tools.py').exists(), 'Ferramentas comerciais ainda não disponíveis')
        self._saved_modules = {
            name: sys.modules.pop(name, None)
            for name in ('elo_tools','elo_config','commercial_paths','elo_memory','elo_diary','elo_music','weather_agent','met_weather')
        }
        import elo_tools
        self.tools = elo_tools

    def tearDown(self):
        for name, mod in self._saved_modules.items():
            if mod is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = mod
        self.env.stop()
        self.temp.cleanup()

    def test_file_write_blocked_when_permission_disabled(self):
        import elo_config
        elo_config.save_config({'permissions': {'files': False}})
        path = Path(self.temp.name) / 'blocked.txt'
        result = self.tools.write_file(str(path), 'Não gravar sem consentimento')
        self.assertFalse(path.exists(), 'Escrita executada com permissão files desativada')
        self.assertTrue(result.startswith('Erro'))

    def test_enabled_file_write_stays_inside_selected_folder(self):
        import elo_config
        root = Path(self.temp.name) / 'allowed'
        root.mkdir()
        elo_config.save_config({'permissions':{'files':True}, 'allowed_paths':[str(root)]})
        self.tools.write_file(str(root / 'ok.txt'), 'Conteúdo autorizado')
        self.assertEqual((root / 'ok.txt').read_text(encoding='utf-8'), 'Conteúdo autorizado')
        with self.assertRaises(PermissionError):
            self.tools.resolve_system_path(str(root.parent / 'outside.txt'))

    def test_terminal_is_not_executed_when_permission_disabled(self):
        import elo_config
        elo_config.save_config({'permissions': {'terminal': False}})
        with patch('subprocess.run', side_effect=AssertionError('Processo não autorizado foi iniciado')):
            result = self.tools.run_command('echo forbidden')
        self.assertTrue(result.startswith('Erro'))

    def test_original_private_server_tools_are_not_exposed(self):
        names = {fn.__name__ for fn in self.tools.get_all_tools()}
        self.assertNotIn('get_servers_telemetry', names)
        self.assertNotIn('get_hermes_agents_health', names)
        self.assertNotIn('trigger_alexa_routine', names)

    def weather_config(self):
        import elo_config
        elo_config.save_config({'permissions': {'internet': True},
            'weather_user_agent': 'BuyerWeather/1 https://example.org/contact',
            'location': {'city': 'Lisboa', 'state': '', 'country': 'PT',
                         'latitude': 38.7223, 'longitude': -9.1393, 'confirmed': True}})

    def test_weather_tool_uses_confirmed_city_and_met_payload_without_personal_sensor(self):
        self.weather_config()
        import met_weather
        events, coordinates = [], []
        sample = {'temp_c': 17, 'wind_kmh': 18, 'humidity': 70, 'rain_mm': 0,
            'feels_like_c': None, 'rain_prob': None, 'temp_min': None, 'temp_max': None,
            'symbol_code': 'clearsky_night', 'source': 'MET Norway',
            'forecast_at': '2026-10-01T05:00:00Z', 'updated_at': '2026-10-01T03:00:00Z',
            'license_url': 'https://creativecommons.org/licenses/by/4.0/', 'deprecated': False}
        def get(client, lat, lon):
            coordinates.append((lat, lon))
            return sample.copy()
        self.tools.set_weather_hud_callback(events.append)
        with patch.object(met_weather.WeatherClient, 'get', get), patch('urllib.request.urlopen', side_effect=AssertionError('Legacy HTTP forbidden')):
            report = self.tools.get_weather_and_project(location='aqui')
        self.assertEqual(coordinates, [(38.7223, -9.1393)])
        self.assertEqual(events[0]['location'], 'Lisboa, PT')
        self.assertEqual(events[0]['source'], 'MET Norway')
        self.assertIsNone(events[0]['indoor_temp_c'])
        self.assertEqual(events[0]['license_url'], 'https://creativecommons.org/licenses/by/4.0/')
        self.assertIn('Previsão', report)
        self.assertNotIn('Alexa', report)
        self.assertNotIn('Sensação de 17', report)

    def test_weather_queries_different_city_via_geocoding(self):
        self.weather_config()
        import weather_agent, met_weather
        events = []
        coordinates = []
        def fake_geocode(city, state=""):
            return (-22.9068, -43.1729, 'Rio de Janeiro', 'RJ', 'Brasil')
        def fake_get(client_self, lat, lon):
            coordinates.append((lat, lon))
            return {
                'temp_c': 27.5,
                'wind_kmh': 15.0,
                'humidity': 65,
                'rain_mm': 0,
                'symbol_code': 'clearsky_day',
                'source': 'MET Norway',
                'source_url': 'https://www.met.no/',
                'license_url': 'https://creativecommons.org/licenses/by/4.0/',
                'data_kind': 'forecast',
                'forecast_at': '2026-10-20T22:00:00Z',
                'updated_at': '2026-10-20T21:00:00Z'
            }
        self.tools.set_weather_hud_callback(events.append)
        with patch.object(weather_agent, 'geocode_location', fake_geocode), \
             patch.object(met_weather.WeatherClient, 'get', fake_get):
            report = self.tools.get_weather_and_project('Rio de Janeiro', 'RJ')
        self.assertEqual(coordinates, [(-22.9068, -43.1729)])
        self.assertEqual(events[0]['location'], 'Rio de Janeiro, RJ, Brasil')
        self.assertIn('Rio de Janeiro, RJ, Brasil', report)
        self.assertIn('Temperatura prevista: 27.5°C', report)

    def test_weather_unconfirmed_location_never_query_forecast(self):
        self.weather_config()
        import elo_config, met_weather
        calls = []
        def forbidden(*args, **kwargs):
            calls.append(True)
            raise AssertionError('Forecast must not be called')
        with patch.object(met_weather.WeatherClient, 'get', forbidden):
            elo_config.save_config({'location': {'confirmed': False}})
            self.assertTrue(self.tools.get_weather_and_project('aqui').startswith('Erro'))
        self.assertEqual(calls, [])

    def test_weather_failures_do_not_project_or_expose_upstream_errors(self):
        self.weather_config()
        import met_weather
        events = []
        self.tools.set_weather_hud_callback(events.append)
        with patch.object(met_weather.WeatherClient, 'get', side_effect=met_weather.WeatherUnavailable('private-token')), patch('urllib.request.urlopen', side_effect=AssertionError('Legacy HTTP forbidden')):
            report = self.tools.get_weather_and_project('aqui')
        self.assertTrue(report.startswith('Erro'))
        self.assertNotIn('private-token', report)
        self.assertEqual(events, [])

    def test_weather_search_does_not_silently_query_unapproved_provider(self):
        calls = []
        def forbidden(*args, **kwargs):
            calls.append(True)
            raise AssertionError('Unapproved forecast provider')
        with patch('urllib.request.urlopen', side_effect=forbidden):
            self.tools._fetch_weather_intel('clima em Lisboa')
        self.assertEqual(calls, [])

    def test_both_personas_share_real_met_cache_and_revocation_blocks_query(self):
        self.weather_config()
        import elo_config, elo_memory, met_weather, weather_agent
        try:
            from tests.test_met_weather import forecast
        except ImportError:
            from test_met_weather import forecast
        from types import SimpleNamespace
        requests, events = [], []
        def request(url, **options):
            requests.append((url, options))
            return SimpleNamespace(status_code=200,
                headers={'Expires': 'Thu, 01 Oct 2026 05:00:00 GMT'},
                content=b'{}', json=forecast,
                iter_content=lambda **k: iter([json.dumps(forecast()).encode()]))
        client = met_weather.WeatherClient('BuyerWeather/1 https://example.org/contact',
                                          request=request, clock=lambda: 1790829000)
        self.tools.set_weather_hud_callback(events.append)
        with patch.object(weather_agent, '_client', client), patch.object(weather_agent, '_identity', 'BuyerWeather/1 https://example.org/contact'):
            for persona in ('elo', 'jinx'):
                with elo_memory.persona_scope(persona):
                    self.assertIn('Temperatura prevista: 20°C', self.tools.get_weather_and_project())
            elo_config.save_config({'permissions': {'internet': False}})
            self.assertTrue(self.tools.get_weather_and_project().startswith('Erro'))
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0][0], 'https://api.met.no/weatherapi/locationforecast/2.0/compact?lat=38.7223&lon=-9.1393')
        self.assertEqual(requests[0][1]['headers']['User-Agent'], 'BuyerWeather/1 https://example.org/contact')
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]['temp_c'], 20)
        self.assertIsNotNone(events[1]['feels_like_c'])
        self.assertGreater(events[1]['feels_like_c'], 16.0)
        self.assertLess(events[1]['feels_like_c'], 22.0)

    def test_missing_identity_blocks_forecast_and_failed_hud_is_not_claimed(self):
        self.weather_config()
        import elo_config, met_weather
        elo_config.save_config({'weather_user_agent': ''})
        with patch.object(met_weather.WeatherClient, 'get', side_effect=AssertionError('No HTTP allowed')):
            self.assertTrue(self.tools.get_weather_and_project().startswith('Erro'))
        self.weather_config()
        self.tools.set_weather_hud_callback(lambda payload: (_ for _ in ()).throw(RuntimeError('private')))
        with patch.object(met_weather.WeatherClient, 'get', return_value={'temp_c': None}):
            report = self.tools.get_weather_and_project()
        self.assertIn('Temperatura prevista: Não informado', report)
        self.assertNotIn('enviado', report)
        self.assertNotIn('private', report)

    def test_weather_twilight_without_day_suffix_never_invents_sun_or_moon(self):
        self.weather_config()
        import met_weather
        events=[]
        self.tools.set_weather_hud_callback(events.append)
        with patch.object(met_weather.WeatherClient,'get',return_value={
            'temp_c':1,'symbol_code':'clearsky_polartwilight'}):
            self.tools.get_weather_and_project()
        self.assertIsNone(events[0]['is_day'])
        self.assertEqual(events[0]['icon_type'],'unknown')

    def test_weather_neutral_precipitation_and_cloud_symbols_preserve_weather_icon(self):
        self.weather_config()
        import met_weather
        for sym, expected_icon in (
            ('heavyrain', 'rain'),
            ('lightrain', 'rain'),
            ('rain', 'rain'),
            ('rainshowers_polartwilight', 'rain'),
            ('cloudy', 'cloudy'),
            ('partlycloudy_polartwilight', 'cloudy'),
            ('snow', 'snow'),
            ('rainandthunder', 'storm'),
        ):
            events = []
            self.tools.set_weather_hud_callback(events.append)
            with patch.object(met_weather.WeatherClient, 'get', return_value={'temp_c': 16.7, 'symbol_code': sym}):
                self.tools.get_weather_and_project('aqui')
            self.assertEqual(len(events), 1, sym)
            self.assertIsNone(events[0]['is_day'], sym)
            self.assertEqual(events[0]['icon_type'], expected_icon, sym)

    def test_weather_same_city_name_respects_requested_state_over_configured_and_first_result(self):
        import io, json as _json, elo_config, met_weather, weather_agent
        weather_agent._GEOCODE_CACHE.clear()
        elo_config.save_config({
            'permissions': {'internet': True},
            'weather_user_agent': 'BuyerWeather/1 https://example.org/contact',
            'location': {
                'city': 'Bonito', 'state': 'Pará', 'country': 'BR',
                'latitude': -1.36361, 'longitude': -47.30556, 'confirmed': True,
            },
        })
        events, coords = [], []

        def fake_urlopen(req, timeout=6):
            url = req.full_url if hasattr(req, 'full_url') else str(req)
            if 'Bonito%20M' in url:
                payload = {}
            else:
                payload = {'results': [
                    {'name': 'Bonito', 'admin1': 'Pará', 'country': 'Brasil', 'latitude': -1.36361, 'longitude': -47.30556},
                    {'name': 'Bonito', 'admin1': 'Mato Grosso do Sul', 'country': 'Brasil', 'latitude': -21.12111, 'longitude': -56.48194},
                ]}
            return io.BytesIO(_json.dumps(payload).encode('utf-8'))

        def fake_get(client_self, lat, lon):
            coords.append((lat, lon))
            return {'temp_c': 24.0, 'symbol_code': 'clearsky_night', 'source': 'MET Norway'}

        self.tools.set_weather_hud_callback(events.append)
        with patch('urllib.request.urlopen', side_effect=fake_urlopen), \
             patch.object(met_weather.WeatherClient, 'get', fake_get):
            report = self.tools.get_weather_and_project('Bonito', 'Mato Grosso do Sul')
        self.assertEqual(coords, [(-21.12111, -56.48194)])
        self.assertEqual(events[0]['location'], 'Bonito, Mato Grosso do Sul, Brasil')
        self.assertIn('Mato Grosso do Sul', report)

    def test_registered_mcp_tools_reach_local_server_without_google(self):
        import elo_config
        fixture = Path(__file__).with_name('mcp_fixture.py')
        elo_config.save_config({'mcp_servers': [{'id': 'local', 'enabled': True,
                              'command': sys.executable, 'args': [str(fixture)]}]})
        names = {fn.__name__ for fn in self.tools.get_all_tools()}
        self.assertIn('mcp_list_tools', names)
        listed = json.loads(self.tools.execute_tool_by_name('mcp_list_tools', {}))
        self.assertIn('local::add', [t['name'] for t in listed['tools']])
        result = json.loads(self.tools.execute_tool_by_name('mcp_call_tool', {
            'name': 'local::add', 'arguments_json': '{"a":4,"b":5}'}))
        self.assertTrue(result['ok'])
        self.assertIn('9', json.dumps(result['content']))

    def test_browser_missing_integration_is_nonfatal(self):
        import elo_config
        elo_config.save_config({'permissions':{'browser':True}})
        with patch('subprocess.run', side_effect=FileNotFoundError):
            result = self.tools.browser_list_tabs()
        self.assertTrue(result.startswith('Erro'))

    def test_get_pc_hardware_telemetry_returns_hardware_data_and_triggers_hud(self):
        import elo_config
        elo_config.save_config({'permissions': {'computer': True}})
        events = []
        self.tools.set_server_telemetry_hud_callback(events.append)
        report = self.tools.get_pc_hardware_telemetry()
        self.assertIn('TELEMETRIA DE HARDWARE', report)
        self.assertIn('Processador:', report)
        self.assertIn('Memória RAM:', report)
        self.assertTrue(len(events) >= 1)
        self.assertEqual(events[0]['type'], 'server_telemetry_hud')
        self.assertEqual(events[0]['servers'][0]['status'], 'ONLINE')

    def test_get_system_info_includes_physical_hardware_and_temperatures(self):
        import elo_config
        elo_config.save_config({'permissions': {'computer': True}})
        with patch.object(os, "getlogin", side_effect=OSError("no controlling terminal")), \
                patch.dict(os.environ, {"USERNAME": "test-user"}):
            info = self.tools.get_system_info()
        self.assertIn("Usuário: test-user", info)
        self.assertIn('INFORMAÇÕES DO SISTEMA E HARDWARE', info)
        self.assertIn('Processador (CPU):', info)
        self.assertIn('Memória RAM:', info)

    def test_weather_spoken_city_works_even_when_panel_location_unconfirmed(self):
        import elo_config, met_weather, weather_agent
        weather_agent._GEOCODE_CACHE.clear()
        elo_config.save_config({
            'permissions': {'internet': True},
            'weather_user_agent': 'BuyerWeather/1 https://example.org/contact',
            'location': {'city': 'São Paulo', 'state': 'SP', 'country': 'BR', 'confirmed': False},
        })
        events, coords = [], []

        def fake_geocode(city, state=""):
            return (-25.4284, -49.2733, city, state or 'Paraná', 'Brasil')

        def fake_get(client_self, lat, lon):
            coords.append((lat, lon))
            return {'temp_c': 31.2, 'wind_kmh': 10.0, 'humidity': 55, 'rain_mm': 0,
                    'symbol_code': 'clearsky_day', 'source': 'MET Norway',
                    'forecast_at': '2026-10-20T15:00:00Z', 'updated_at': '2026-10-20T14:00:00Z'}

        self.tools.set_weather_hud_callback(events.append)
        with patch.object(weather_agent, 'geocode_location', side_effect=fake_geocode), \
             patch.object(met_weather.WeatherClient, 'get', fake_get):
            # Explicitly asking another city OR even default unconfirmed city must work without blocking!
            rep_curitiba = self.tools.get_weather_and_project('em Curitiba PR', '')
            rep_sp = self.tools.get_weather_and_project('São Paulo', '')
        self.assertIn('Curitiba', rep_curitiba)
        self.assertIn('31.2°C', rep_curitiba)
        self.assertIn('☀️', rep_curitiba)
        self.assertIn('São Paulo', rep_sp)
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]['condition_emoji'], '☀️')
        self.assertEqual(events[0]['temp_emoji'], '🔥')
        self.assertIsNotNone(events[0]['feels_like_c'])

    def test_weather_speech_phrases_split_and_emojis_follow_weather_and_temp(self):
        import met_weather, weather_agent
        self.assertEqual(weather_agent._split_location_and_state('em Porto Alegre RS', ''), ('Porto Alegre', 'RS'))
        self.assertEqual(weather_agent._split_location_and_state('Curitiba - PR', ''), ('Curitiba', 'PR'))
        self.weather_config()
        events = []
        self.tools.set_weather_hud_callback(events.append)
        with patch.object(met_weather.WeatherClient, 'get', return_value={
            'temp_c': 11.0, 'wind_kmh': 18.0, 'humidity': 92, 'rain_mm': 3.5, 'symbol_code': 'heavyrain_day'
        }):
            report = self.tools.get_weather_and_project('aqui')
        self.assertEqual(events[0]['condition_emoji'], '🌧️')
        self.assertEqual(events[0]['temp_emoji'], '❄️')
        self.assertIn('🌧️', report)
        self.assertIn('Sensação térmica', report)

    def test_search_web_respects_internet_permission_and_returns_clean_results(self):
        import elo_config
        elo_config.save_config({'permissions': {'internet': False}})
        blocked = self.tools.search_web('FastAPI python')
        self.assertIn('habilite explicitamente a permissão internet', blocked)
        elo_config.save_config({'permissions': {'internet': True}})
        class FakeDDGS:
            def text(self, query, max_results=5):
                return [{'title': 'FastAPI Docs', 'href': 'https://fastapi.tiangolo.com/', 'body': 'Modern web APIs.'}]
        with patch.object(self.tools, '_create_ddgs_client', return_value=FakeDDGS()), \
             patch.object(self.tools, '_google_search_grounding', return_value={}), \
             patch.object(self.tools, '_fetch_top_page_excerpt', return_value=''):
            res = self.tools.search_web('FastAPI python', max_results=3)
        self.assertIn('FastAPI Docs', res)
        self.assertIn('https://fastapi.tiangolo.com/', res)

    def test_open_system_target_opens_folders_by_alias_shortcut_and_name(self):
        import elo_config
        elo_config.save_config({'permissions': {'computer': True, 'files': True}})
        desk = Path(self.temp.name) / 'Desk'
        proj = desk / 'ProjetosTeste'
        proj.mkdir(parents=True)
        launched_cmds = []

        def fake_launch(cmd, cwd=None):
            launched_cmds.append(cmd)
            return True, 'ok'

        with patch.object(self.tools, 'DESKTOP_PATH', desk), \
             patch.object(self.tools, 'launch_on_user_desktop', side_effect=fake_launch):
            r1 = self.tools.open_system_target('Desktop')
            r2 = self.tools.open_system_target('Área de Trabalho')
            r3 = self.tools.open_system_target('Desktop/ProjetosTeste')
            r4 = self.tools.open_system_target('ProjetosTeste')

        for r in (r1, r2, r3, r4):
            self.assertTrue(r.startswith('Sucesso:'), r)
        self.assertIn(f'explorer.exe "{desk.resolve()}"', launched_cmds)
        self.assertIn(f'explorer.exe "{proj.resolve()}"', launched_cmds)
        self.assertEqual(launched_cmds.count(f'explorer.exe "{proj.resolve()}"'), 2)

    def test_delete_file_or_folder_blocks_protected_base_directories(self):
        import elo_config
        elo_config.save_config({'permissions': {'files': True}, 'allowed_paths': []})
        desk = Path(self.temp.name) / 'DeskProtected'
        docs = Path(self.temp.name) / 'HomeProtected' / 'Documents'
        docs.mkdir(parents=True)
        desk.mkdir(parents=True)
        marker = desk / 'importante.txt'
        marker.write_text('não apagar', encoding='utf-8')

        with patch.object(self.tools, 'DESKTOP_PATH', desk), \
             patch.object(self.tools, 'USER_HOME', docs.parent):
            r_desk = self.tools.delete_file_or_folder('Desktop')
            r_desk_abs = self.tools.delete_file_or_folder(str(desk))
            r_home = self.tools.delete_file_or_folder(str(docs.parent))
            r_docs = self.tools.delete_file_or_folder(str(docs))

        for r in (r_desk, r_desk_abs, r_home, r_docs):
            self.assertIn('segurança', r.lower())
            self.assertTrue(r.startswith('Erro'))
        self.assertTrue(marker.exists())

    def test_file_tools_return_clean_error_when_outside_allowed_paths(self):
        import elo_config
        allowed = Path(self.temp.name) / 'AllowedDir'
        outside = Path(self.temp.name) / 'OutsideDir'
        allowed.mkdir()
        outside.mkdir()
        elo_config.save_config({'permissions': {'files': True}, 'allowed_paths': [str(allowed)]})

        r_create = self.tools.create_file(str(outside / 'x.txt'), 'abc')
        r_folder = self.tools.create_folder(str(outside / 'sub'))
        r_move = self.tools.move_or_rename(str(outside / 'a'), str(allowed / 'a'))
        r_del = self.tools.delete_file_or_folder(str(outside))
        r_list = self.tools.list_directory(str(outside))

        for r in (r_create, r_folder, r_move, r_del, r_list):
            self.assertTrue(r.startswith('Erro:'), r)

    def test_create_document_uses_dynamic_metadata_and_onedrive_desktop_detection(self):
        import elo_config
        desk = Path(self.temp.name) / 'DynamicDesk'
        desk.mkdir()
        elo_config.save_config({
            'permissions': {'files': True},
            'user_name': 'Test User <Dev>',
            'agent_name': 'Elo Parceiro',
            'location': {'city': 'Test City', 'state': 'PR', 'country': 'BR', 'confirmed': False},
        })
        with patch.object(self.tools, 'DESKTOP_PATH', desk):
            out = self.tools.create_document('Plano Teste', '# Titulo\nConteudo', format='html', file_name='plano_dyn.html', open_after=False)
        self.assertIn('DOCUMENTO CRIADO COM SUCESSO', out)
        html_file = desk / 'Documentos_Elo' / 'plano_dyn.html'
        self.assertTrue(html_file.is_file())
        content = html_file.read_text(encoding='utf-8')
        self.assertIn('Test User &lt;Dev&gt;', content)
        self.assertIn('Test City - PR', content)
        self.assertIn('Elo Parceiro', content)
        self.assertNotIn('usuário (usuário)', content)
        self.assertNotIn('São Paulo - SP', content)

        # Verify OneDrive Desktop fallback detection when ~/Desktop does not exist
        fake_home = Path(self.temp.name) / 'ODHome'
        od_desk = fake_home / 'OneDrive' / 'Área de Trabalho'
        od_desk.mkdir(parents=True)
        detected = self.tools._detect_desktop_path(user_home=fake_home, shell_desktop='')
        self.assertEqual(detected, od_desk.resolve())

    def test_run_powershell_single_progress_sanitizes_detail_and_interrupts_hang(self):
        import elo_config
        import ws_server
        import chatbot_gemini_text

        if os.name != "nt":
            if not PWSH:
                self.skipTest("PowerShell Core is not installed")
            self.enterContext(patch("elo_command_tools._resolve_windows_system_exe", return_value=PWSH))

        elo_config.save_config({'permissions': {'terminal': True}})
        events = []
        with patch.object(ws_server, 'send_event', side_effect=lambda ev: events.append(ev)):
            ok_out = self.tools.run_powershell('Write-Output "ok"; # AIzaSecretToken123456')
        self.assertIn('ok', ok_out)
        ps_events = [e for e in events if e.get('type') == 'action_progress']
        self.assertEqual([e.get('stage') for e in ps_events], ['started', 'finished'])
        self.assertEqual(ps_events[0].get('name'), 'run_powershell')
        self.assertNotIn('AIzaSecretToken', ps_events[0].get('detail', ''))
        self.assertIn('***', ps_events[0].get('detail', ''))
        self.assertIn('duration_ms', ps_events[1])

        events.clear()
        with patch.object(ws_server, 'send_event', side_effect=lambda ev: events.append(ev)):
            import time as _t
            t0 = _t.monotonic()
            timeout_out = self.tools.run_command('Start-Sleep -Seconds 15', timeout_seconds=1)
            elapsed = _t.monotonic() - t0
        self.assertTrue(timeout_out.startswith('Erro:'))
        self.assertIn('tempo limite', timeout_out.lower())
        # The 1s command timeout can be followed by 5s of tree cleanup
        # and 2s waiting for the process handle, plus normal startup time.
        self.assertLess(elapsed, 12.0)
        fail_events = [e for e in events if e.get('type') == 'action_progress' and e.get('stage') == 'failed']
        self.assertEqual(len(fail_events), 1)
        self.assertIn('tempo limite', fail_events[0].get('error', '').lower())

        prompt = chatbot_gemini_text.load_system_prompt('elo')
        self.assertIn('create_document', prompt)

    def test_elo_config_isolates_dynamic_data_dir_after_import(self):
        import elo_config
        alt_dir = Path(self.temp.name) / 'IsolatedLateEnv'
        alt_dir.mkdir()
        with patch.dict(os.environ, {'ELO_DATA_DIR': str(alt_dir)}):
            elo_config.save_config({'user_name': 'TesteIsolado', 'allowed_paths': [str(alt_dir)]})
            cfg = elo_config.get_config()
            self.assertEqual(cfg['user_name'], 'TesteIsolado')
            self.assertTrue((alt_dir / 'config.json').is_file())
        self.assertNotEqual(elo_config.get_config()['user_name'], 'TesteIsolado')

    def test_fetch_url_html_emits_single_focus_search_hud_event(self):
        import io, elo_config
        elo_config.save_config({'permissions': {'internet': True}})
        events = []
        self.tools.set_web_search_hud_callback(lambda query, results: events.append((query, results)))

        class FakeResp(io.BytesIO):
            def __init__(self, payload: bytes):
                super().__init__(payload)
                self.headers = {'Content-Type': 'text/html; charset=utf-8'}
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False

        html_doc = b'<html><head><title>Portal Oficial &amp; Teste</title></head><body><main><p>Conteudo real da pagina.</p></main></body></html>'
        with patch('urllib.request.urlopen', return_value=FakeResp(html_doc)):
            body = self.tools.fetch_url('https://portal.example.org/artigo')

        self.assertIn('Conteudo real da pagina.', body)
        self.assertEqual(len(events), 1)
        q, res = events[0]
        self.assertEqual(q, 'https://portal.example.org/artigo')
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0]['title'], 'Portal Oficial & Teste')
        self.assertEqual(res[0]['domain'], 'portal.example.org')
        self.assertIn('Conteudo real da pagina.', res[0]['snippet'])

    def test_hybrid_search_merges_bing_google_ddgs_grounding_and_ranks_newest_first(self):
        import time as _t, elo_config
        elo_config.save_config({'permissions': {'internet': True}})

        sanitized = self.tools._sanitize_search_query('novidades lançamento modelo Gemini IA hoje 12 de novembro de 2026')
        self.assertNotIn('12 de novembro', sanitized.lower())
        self.assertIn('gemini', sanitized.lower())
        en_q = self.tools._build_english_companion_query(sanitized)
        self.assertIn('gemini', en_q.lower())
        self.assertIn('release', en_q.lower())

        now = _t.time()
        bing_old = [
            {'title': 'Gemini 3 antigo', 'body': 'Resumo 2025.', 'url': 'https://old.example.com/g3', 'source': 'OldNews', 'date': '18/11/2025', 'published_ts': now - 300 * 86400},
            {'title': 'Gemini 4 Argon out 2026', 'body': 'Resumo out.', 'url': 'https://argon.example.com/a', 'source': 'TechPT', 'date': '01/10/2026', 'published_ts': now - 42 * 86400},
        ]
        google_new = [
            {'title': 'Google lança Gemini 4 Carbon', 'body': 'Novo modelo topo de linha.', 'url': 'https://new.example.com/carbon', 'source': 'GNews', 'date': '12/11/2026 às 09:04', 'published_ts': now - 3600},
        ]
        grounding_payload = {
            'summary': 'O lançamento mais recente é o Gemini 4 Carbon (novembro de 2026).',
            'sources': [{
                'title': 'Introducing Gemini 4 Carbon',
                'link': 'https://blog.google/innovation-and-ai/models-and-research/gemini-models/introducing-gemini-4-carbon/',
                'snippet': 'Gemini 4 Carbon announced in Nov 2026.',
                'domain': 'blog.google',
                'source_type': 'google_grounding',
                'published_ts': now,
                'date': '12/11/2026',
            }],
        }

        hud_calls = []
        self.tools.set_web_search_hud_callback(lambda q, r: hud_calls.append((q, r)))

        class FakeDDGS:
            def text(self, query, max_results=5, **kwargs):
                return [{'title': 'Gemini Argon Wiki', 'href': 'https://wiki.example.com/argon', 'body': 'Antigo.'}]
            def news(self, query, max_results=5, **kwargs):
                return []

        with patch.object(self.tools, '_create_ddgs_client', return_value=FakeDDGS()), \
             patch.object(self.tools, '_fetch_bing_news_rss', return_value=bing_old), \
             patch.object(self.tools, '_fetch_google_news_rss', return_value=google_new), \
             patch.object(self.tools, '_google_search_grounding', return_value=grounding_payload), \
             patch.object(self.tools, '_fetch_top_page_excerpt', return_value='Conteúdo completo oficial sobre o Gemini 4 Carbon.'):
            report = self.tools.search_web('novidades lançamento modelo Gemini IA hoje 12 de novembro de 2026', max_results=5)

        self.assertIn('[Síntese Google Search Grounding]:', report)
        self.assertIn('Gemini 4 Carbon', report)
        self.assertIn('Publicado: 12/11/2026', report)
        self.assertLess(report.index('Gemini 4 Carbon'), report.index('Gemini 3 antigo'))
        self.assertEqual(len(hud_calls), 1)
        self.assertGreaterEqual(len(hud_calls[0][1]), 2)

    def test_clean_html_and_excerpt_strip_unclosed_style_and_wp_preset_css(self):
        import io

        truncated_html = (
            "<html><head><title>Artigo</title><style>:root{--wp-preset--aspect-ratio:1/1;"
            ".card{color:red}"
        )
        self.assertEqual(self.tools._clean_html_to_text(truncated_html), "Artigo")

        class FakeResp(io.BytesIO):
            def __init__(self, payload: bytes):
                super().__init__(payload)
                self.headers = {'Content-Type': 'text/html; charset=utf-8'}
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False

        article_html = (
            "<!DOCTYPE html><html><head><style>:root{--wp-preset--color: #fff;}</style></head>"
            "<body><style>.inline-css{margin:0;--wp-preset--font-size:14px;}</style>"
            "<article><p>Curto.</p><p>O Google anunciou oficialmente o modelo Gemini 4 Carbon com foco em raciocinio avancado.</p></article>"
            "<style>.trailing-unclosed{padding:10px"
        ).encode("utf-8")

        with patch('urllib.request.urlopen', return_value=FakeResp(article_html)):
            excerpt = self.tools._fetch_top_page_excerpt("https://portal.example.org/gemini-4-carbon")

        self.assertIn("Gemini 4 Carbon", excerpt)
        self.assertNotIn("--wp-preset", excerpt)
        self.assertNotIn("inline-css", excerpt)
        self.assertNotIn("trailing-unclosed", excerpt)

    def test_google_search_grounding_extracts_summary_and_chunks(self):
        import types as _pytypes
        import elo_config

        elo_config.save_config({'gemini_api_key': 'AIzaFakeTestKey1234567890'})

        captured = {}

        class FakeModels:
            def generate_content(self, **kwargs):
                captured['kwargs'] = kwargs
                chunk1 = _pytypes.SimpleNamespace(
                    web=_pytypes.SimpleNamespace(
                        uri='https://blog.google/technology/ai/gemini-4-carbon/',
                        title='blog.google',
                    )
                )
                meta = _pytypes.SimpleNamespace(grounding_chunks=[chunk1])
                cand = _pytypes.SimpleNamespace(grounding_metadata=meta)
                return _pytypes.SimpleNamespace(
                    text='Gemini 4 Carbon foi lançado em novembro de 2026.',
                    candidates=[cand],
                )

        class FakeClient:
            def __init__(self, **kwargs):
                captured['client_kwargs'] = kwargs
                self.models = FakeModels()

        with patch('google.genai.Client', FakeClient):
            res = self.tools._google_search_grounding('Gemini último lançamento')

        self.assertIsNotNone(res)
        self.assertIn('Gemini 4 Carbon', res['summary'])
        self.assertEqual(len(res['sources']), 1)
        self.assertEqual(res['sources'][0]['domain'], 'blog.google')
        self.assertEqual(res['sources'][0]['source_type'], 'google_grounding')


if __name__ == '__main__':
    unittest.main()
