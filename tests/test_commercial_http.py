import http.client
import http.server
import importlib
import json
import os
from pathlib import Path
import queue
import sys
import tempfile
import threading
import unittest
import urllib.parse
from unittest.mock import patch
from link_fixture import directory_link

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

class LocalHTTPTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        env=patch.dict(os.environ, {'ELO_DATA_DIR':self.temp.name});env.start();self.addCleanup(env.stop)
        saved = {name: sys.modules.pop(name, None) for name in ('ws_server','elo_config','commercial_paths','elo_music')}
        def _restore_core():
            for name, mod in saved.items():
                if mod is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = mod
        self.addCleanup(_restore_core)
        self.ws=importlib.import_module('ws_server')

    def server(self, with_frontend=False):
        ready=queue.Queue()
        real_server=http.server.ThreadingHTTPServer
        class CapturedServer(real_server):
            def __init__(server,*args,**kwargs):
                super().__init__(*args,**kwargs);ready.put(server)
        dist=Path(self.temp.name)/'dist'
        if with_frontend:
            dist.mkdir(exist_ok=True);(dist/'index.html').write_text('<p>Local UI</p>',encoding='utf8')
        patches=[patch.object(self.ws,'HTTP_PORT',0),patch.object(self.ws,'_DIST_DIR',dist),
                 patch.object(self.ws.http.server,'ThreadingHTTPServer',CapturedServer)]
        for p in patches:p.start()
        thread=threading.Thread(target=self.ws._serve_http,daemon=True);thread.start()
        server=ready.get(timeout=3)
        def cleanup():
            server.shutdown();thread.join(timeout=3)
            for p in reversed(patches):p.stop()
        self.addCleanup(cleanup)
        return server.server_port

    def request(self,port,method='GET',path='/api/status',body=None,headers=None):
        conn=http.client.HTTPConnection('127.0.0.1',port,timeout=3)
        try:
            conn.request(method,path,body=body,headers=headers or {})
            response=conn.getresponse()
            return response.status,dict(response.getheaders()),response.read()
        finally:conn.close()

    def test_external_origin_cannot_read_or_mutate_in_either_handler(self):
        for front in (False,True):
            port=self.server(front)
            for method in ('GET','POST','OPTIONS','HEAD'):
                status,headers,_=self.request(port,method,path='/api/config',body='{}' if method=='POST' else None,
                    headers={'Origin':'https://untrusted.example','Content-Type':'application/json'})
                self.assertEqual(status,403,(front,method))
                self.assertNotEqual(headers.get('Access-Control-Allow-Origin'),'*')

    def test_missing_frontend_displays_elo_identity_in_portuguese(self):
        port=self.server()
        status,_,body=self.request(port,path='/')
        self.assertEqual(status,200)
        html=body.decode('utf8')
        self.assertIn('<title>ULTRON</title>',html)
        self.assertIn('A interface ainda não foi compilada',html)

    def test_missing_null_or_wrong_local_origin_cannot_save_configuration(self):
        port=self.server()
        for origin in (None,'null','http://localhost:1','http://127.0.0.1.evil.example:'+str(port)):
            headers={'Content-Type':'application/json'}
            if origin is not None:headers['Origin']=origin
            status,_,_=self.request(port,'POST','/api/config',body='{"agent_name":"untrusted"}',headers=headers)
            self.assertEqual(status,403,origin)
        import elo_config
        self.assertEqual(elo_config.get_config()['agent_name'],'ULTRON')

    def test_local_ui_can_read_and_save_without_wildcard_cors(self):
        port=self.server(True);origin=f'http://127.0.0.1:{port}'
        self.assertEqual(self.request(port)[0],200)
        status,headers,body=self.request(port,'POST','/api/config',body='{"agent_name":"Orion"}',
            headers={'Origin':origin,'Content-Type':'application/json'})
        self.assertEqual(status,200);self.assertEqual(json.loads(body)['config']['agent_name'],'Orion')
        self.assertNotEqual(headers.get('Access-Control-Allow-Origin'),'*')
        self.assertEqual(self.request(port,path='/')[0],200)

    def test_rebinding_host_and_cross_site_metadata_are_rejected(self):
        port=self.server(True)
        self.assertEqual(self.request(port,headers={'Host':f'untrusted.example:{port}'})[0],403)
        self.assertEqual(self.request(port,headers={'Host':f'localhost:1'})[0],403)
        self.assertEqual(self.request(port,headers={'Sec-Fetch-Site':'cross-site'})[0],403)

    def test_weather_http_configuration_reaches_both_personas_and_revocation_blocks_hud(self):
        # Only upstream HTTP is replaced: config persistence, tool permission,
        # MET parser/cache and callback payload remain production code.
        from types import SimpleNamespace
        from test_met_weather import forecast
        saved_tools = {name: sys.modules.pop(name, None) for name in ('elo_tools', 'weather_agent', 'elo_memory')}
        def _restore_tools():
            for name, mod in saved_tools.items():
                if mod is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = mod
        self.addCleanup(_restore_tools)
        import elo_tools, weather_agent, met_weather, elo_memory
        port = self.server(True)
        headers = {'Origin': f'http://127.0.0.1:{port}', 'Content-Type': 'application/json'}
        identity = 'IntegrationWeather/1 https://example.org/contact'
        update = {'permissions': {'internet': True}, 'weather_user_agent': identity,
            'location': {'city': 'Aracaju', 'state': 'SE', 'country': 'BR',
                'latitude': -10.9472, 'longitude': -37.0731, 'confirmed': True}}
        status, _, body = self.request(port, 'POST', '/api/config',
            body=json.dumps(update), headers=headers)
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)['config']['location']['confirmed'])
        status, _, body = self.request(port, path='/api/config')
        self.assertEqual(json.loads(body)['location']['city'], 'Aracaju')
        requests, events = [], []
        def request(url, **options):
            requests.append(url)
            return SimpleNamespace(status_code=200,
                headers={'Expires': 'Thu, 01 Oct 2026 05:00:00 GMT'},
                iter_content=lambda **k: iter([json.dumps(forecast()).encode()]))
        client = met_weather.WeatherClient(identity, request=request, clock=lambda: 1790829000)
        elo_tools.set_weather_hud_callback(events.append)
        self.addCleanup(elo_tools.set_weather_hud_callback, None)
        with patch.object(weather_agent, '_client', client), patch.object(weather_agent, '_identity', identity):
            for persona in ('elo', 'jinx'):
                with elo_memory.persona_scope(persona):
                    self.assertIn('Temperatura prevista: 20°C', elo_tools.get_weather_and_project())
            self.assertEqual(requests, ['https://api.met.no/weatherapi/locationforecast/2.0/compact?lat=-10.9472&lon=-37.0731'])
            self.assertEqual(len(events), 2)
            for event in events:
                self.assertEqual(event['location'], 'Aracaju, SE, BR')
                self.assertEqual(event['data_kind'], 'forecast')
                self.assertEqual(event['forecast_at'], '2026-10-01T04:00:00Z')
                self.assertEqual(event['license_url'], 'https://creativecommons.org/licenses/by/4.0/')
            status, _, _ = self.request(port, 'POST', '/api/config',
                body='{"permissions":{"internet":false}}', headers=headers)
            self.assertEqual(status, 200)
            self.assertTrue(elo_tools.get_weather_and_project().startswith('Erro'))
            self.assertEqual(len(events), 2)
            self.assertEqual(len(requests), 1)

    def test_weather_test_endpoint_checks_provider_without_saving_configuration(self):
        import elo_config
        import met_weather
        port = self.server(True)
        origin = f'http://127.0.0.1:{port}'
        headers = {'Origin': origin, 'Content-Type': 'application/json'}
        identity = 'WeatherTest/1 https://example.org/contact'
        elo_config.save_config({'permissions': {'internet': True}})
        before = elo_config.get_config()
        with patch.object(met_weather, 'WeatherClient') as weather_client:
            weather_client.return_value.get.return_value = {
                'temp_c': 21.4, 'forecast_at': '2026-12-04T12:00:00Z',
                'updated_at': '2026-12-04T09:00:00Z',
            }
            status, _, body = self.request(port, 'POST', '/api/config/weather/test',
                body=json.dumps({'latitude': -23.55, 'longitude': -46.63,
                    'weather_user_agent': identity}), headers=headers)
        result = json.loads(body)
        self.assertEqual(status, 200)
        self.assertTrue(result['ok'])
        self.assertEqual(result['provider'], 'MET Norway')
        self.assertEqual(result['temp_c'], 21.4)
        self.assertNotIn(identity, body.decode('utf8'))
        weather_client.assert_called_once_with(identity)
        weather_client.return_value.get.assert_called_once_with(-23.55, -46.63)
        self.assertEqual(elo_config.get_config(), before)

    def test_weather_test_endpoint_respects_permissions_and_validates_inputs(self):
        import elo_config
        import met_weather
        port = self.server(True)
        headers = {'Origin': f'http://127.0.0.1:{port}', 'Content-Type': 'application/json'}
        elo_config.save_config({'permissions': {'internet': False}})
        with patch.object(met_weather, 'WeatherClient') as weather_client:
            status, _, body = self.request(port, 'POST', '/api/config/weather/test',
                body=json.dumps({'latitude': 0, 'longitude': 0,
                    'weather_user_agent': 'WeatherTest/1 https://example.org/contact'}), headers=headers)
            self.assertEqual(status, 403)
            self.assertIn('permissão de Internet', json.loads(body)['error'])
            weather_client.assert_not_called()

            elo_config.save_config({'permissions': {'internet': True}})
            for payload in (
                {'latitude': 91, 'longitude': 0, 'weather_user_agent': 'WeatherTest/1 https://example.org'},
                {'latitude': 0, 'longitude': 0, 'weather_user_agent': ''},
            ):
                status, _, body = self.request(port, 'POST', '/api/config/weather/test',
                    body=json.dumps(payload), headers=headers)
                self.assertEqual(status, 400)
                self.assertFalse(json.loads(body)['ok'])
            weather_client.assert_not_called()

    def test_large_or_malformed_json_is_rejected_before_config_changes(self):
        port=self.server();headers={'Origin':f'http://127.0.0.1:{port}','Content-Type':'application/json'}
        for payload,expected in (('{' ,400),('[]',400),('null',400)):
            self.assertEqual(self.request(port,'POST','/api/config',body=payload,headers=headers)[0],expected)
        # Refuse oversized length before consuming any bytes. Upload already in flight
        # may be aborted by Windows when the server closes with unread input.
        headers['Content-Length']='300000'
        self.assertEqual(self.request(port,'POST','/api/config',headers=headers)[0],413)

    def test_active_oversized_upload_cannot_change_configuration_even_if_tcp_is_aborted(self):
        port=self.server();headers={'Origin':f'http://127.0.0.1:{port}','Content-Type':'application/json'}
        try:
            self.assertEqual(self.request(port,'POST','/api/config',
                body=json.dumps({'agent_name':'X'*300000}),headers=headers)[0],413)
        except (ConnectionAbortedError,ConnectionResetError,BrokenPipeError):
            pass  # Rejection during an in-flight upload, not permission to mutate.
        status,_,body=self.request(port,path='/api/config')
        self.assertEqual(status,200);self.assertEqual(json.loads(body)['agent_name'],'ULTRON')

    def test_local_mute_uses_validated_body_and_forms_are_not_accepted(self):
        port=self.server(True);headers={'Origin':f'http://127.0.0.1:{port}','Content-Type':'application/json'}
        status,_,body=self.request(port,'POST','/api/mute',body='{"muted":true}',headers=headers)
        self.assertEqual(status,200);self.assertTrue(json.loads(body)['muted'])
        headers['Content-Type']='application/x-www-form-urlencoded'
        self.assertEqual(self.request(port,'POST','/api/mute',body='muted=false',headers=headers)[0],415)
        self.assertTrue(self.ws.is_muted())

    def test_duplicate_headers_chunking_and_negative_length_are_rejected_without_body_read(self):
        port=self.server()
        cases=[([('Origin',f'http://127.0.0.1:{port}')]*2,403),
               ([('Content-Length','0'),('Content-Length','0')],400),
               ([('Content-Length','-1')],400),([('Transfer-Encoding','chunked')],400)]
        for extra,expected in cases:
            conn=http.client.HTTPConnection('127.0.0.1',port,timeout=3)
            try:
                conn.putrequest('POST','/api/config')
                if not any(k=='Origin' for k,v in extra):conn.putheader('Origin',f'http://127.0.0.1:{port}')
                for k,v in extra:conn.putheader(k,v)
                conn.endheaders()
                response=conn.getresponse();self.assertEqual(response.status,expected,extra);response.read()
            finally:conn.close()

    def test_api_failures_return_useful_generic_errors_without_exception_details(self):
        # The failure occurs below each real route, not in a mocked HTTP handler.
        cases=[('GET','/api/config','elo_config.get_config'),
               ('POST','/api/config','elo_config.save_config'),
               ('POST','/api/config/test-key','elo_config.test_api_key'),
               ('POST','/api/config/sync-bionic','elo_config.sync_bionic_mcp'),
               ('POST','/api/chat','ws_server._get_gemini_chat'),
               ('GET','/api/memory/recent','elo_memory.get_current_session_turns'),
               ('GET','/api/diary','elo_diary.list_diary_entries'),
               ('GET','/api/diary/note?file=example.md','elo_diary.get_diary_note_content'),
               ('POST','/api/diary/open-folder','elo_diary.ensure_diary_dir'),
               ('GET','/api/music/list','elo_music.list_tracks'),
               ('POST','/api/music/open-folder','elo_music.ensure_music_dir'),
               ('POST','/api/music/next','elo_tools.control_music'),
               ('POST','/api/music/prev','elo_tools.control_music'),
               ('POST','/api/vision/toggle','elo_tools.toggle_screen_vision')]
        import elo_config
        elo_config.save_config({'permissions':{'media':True}})
        for front in (False,True):
            port=self.server(front)
            headers={'Origin':f'http://127.0.0.1:{port}','Content-Type':'application/json'}
            for method,path,boundary in cases:
                with self.subTest(front=front,path=path):
                    with patch(boundary,side_effect=RuntimeError('FICTIONAL_PRIVATE_VALUE')):
                        with self.assertLogs(self.ws.logger,level='ERROR') as logs:
                            status,_,raw=self.request(port,method,path,
                                body='{"message":"teste"}' if method=='POST' else None,headers=headers)
                    self.assertEqual(status,500)
                    result=json.loads(raw)
                    self.assertTrue(result.get('error'))
                    self.assertNotIn('FICTIONAL_PRIVATE_VALUE',raw.decode())
                    self.assertNotIn('FICTIONAL_PRIVATE_VALUE','\n'.join(logs.output))
                    self.assertTrue(all(record.exc_info is None for record in logs.records))
            self.assertEqual(self.request(port)[0],200)
            self.assertEqual(self.ws._current_state,'idle')

    def test_api_chat_rate_limit_and_invalid_key_return_clear_messages_without_secrets(self):
        port=self.server(True)
        headers={'Origin':f'http://127.0.0.1:{port}','Content-Type':'application/json'}
        with patch('ws_server._get_gemini_chat',side_effect=RuntimeError('429 RESOURCE_EXHAUSTED: secret-project-id')):
            with self.assertLogs(self.ws.logger,level='ERROR') as logs:
                status,_,raw=self.request(port,'POST','/api/chat',body='{"message":"oi"}',headers=headers)
        self.assertEqual(status,500)
        result=json.loads(raw)
        self.assertEqual(result.get('code'),'rate_limit')
        self.assertIn('rate limit',result.get('error','').lower())
        self.assertIn('sem cota',result.get('error','').lower())
        self.assertIn('troque a chave api ou aguarde algum tempo',result.get('error','').lower())
        self.assertNotIn('secret-project-id',raw.decode())
        self.assertNotIn('secret-project-id','\n'.join(logs.output))

    def test_music_stream_requires_permission_and_never_reads_outside_allowed_paths(self):
        import elo_config
        allowed=Path(self.temp.name)/'allowed';allowed.mkdir()
        track=allowed/'faixa.mp3';track.write_bytes(b'allowed-audio')
        private=Path(self.temp.name)/'private.mp3';private.write_bytes(b'private-audio')
        for front in (False,True):
            port=self.server(front)
            elo_config.save_config({'permissions':{'media':False}})
            path='/api/music/stream?path='+urllib.parse.quote(str(track))
            for method in ('GET','HEAD'):
                self.assertEqual(self.request(port,method,path)[0],403)
            elo_config.save_config({'permissions':{'media':True},'allowed_paths':[str(allowed)]})
            status,_,body=self.request(port,path=path)
            self.assertEqual(status,200);self.assertEqual(body,b'allowed-audio')
            self.assertEqual(self.request(port,'HEAD',path)[0],200)
            for method in ('GET','HEAD'):
                status,_,body=self.request(port,method,'/api/music/stream?path='+urllib.parse.quote(str(private)))
                self.assertEqual(status,404);self.assertNotIn(b'private-audio',body)

    def test_music_stream_range_and_state_sync_endpoints(self):
        import elo_config, elo_music, elo_tools
        allowed=Path(self.temp.name)/'allowed';allowed.mkdir()
        t1=allowed/'AAA - First Song.mp3';t1.write_bytes(b'0123456789abcdef')
        t2=allowed/'BBB - Second Song.mp3';t2.write_bytes(b'fedcba9876543210')
        private=Path(self.temp.name)/'private.mp3';private.write_bytes(b'private-audio')
        elo_config.save_config({'permissions':{'media':True},'allowed_paths':[str(allowed)]})
        loaded=elo_music.load_external_folder(str(allowed))
        self.assertTrue(loaded.get('ok'))
        port=self.server(True)
        headers={'Origin':f'http://127.0.0.1:{port}','Content-Type':'application/json'}

        # Byte range requests must return 206 Partial Content
        stream_path='/api/music/stream?path='+urllib.parse.quote(str(t2))
        status,resp_headers,body=self.request(port,'GET',stream_path,headers={'Range':'bytes=2-6'})
        self.assertEqual(status,206)
        self.assertEqual(resp_headers.get('Content-Range'),'bytes 2-6/16')
        self.assertEqual(body,b'dcba9')

        # /api/music/state syncs active playing track so get_current_song_info matches browser player
        sync_body=json.dumps({'playing':True,'client_id':'tab-main','track':{'filename':t2.name,'path':str(t2),'title':'Second Song','artist':'BBB'}})
        status,_,raw=self.request(port,'POST','/api/music/state',body=sync_body,headers=headers)
        self.assertEqual(status,200)
        self.assertTrue(json.loads(raw).get('playing'))
        self.assertIn('Second Song',elo_tools.get_current_song_info())

        # Unloading/closing an idle secondary tab must NOT clear tab-main playback
        unload_other=json.dumps({'playing':False,'track':None,'client_id':'tab-idle','from_unload':True})
        status,_,raw=self.request(port,'POST','/api/music/state',body=unload_other,headers=headers)
        self.assertEqual(status,200)
        self.assertTrue(json.loads(raw).get('playing'))
        self.assertIn('Second Song',elo_tools.get_current_song_info())

        # Unauthorized private track cannot be injected via /api/music/state
        bad_body=json.dumps({'playing':True,'track':{'filename':private.name,'path':str(private),'title':'Secret','artist':'Evil'}})
        status,_,_=self.request(port,'POST','/api/music/state',body=bad_body,headers=headers)
        self.assertEqual(status,404)

        # /api/music/prev and /api/music/next include resolved track + url in HTTP payload
        elo_music.set_current_track({'filename':t1.name,'path':str(t1),'title':'First Song','artist':'AAA'})
        status,_,raw=self.request(port,'POST','/api/music/next',body='{}',headers=headers)
        self.assertEqual(status,200)
        nxt=json.loads(raw)
        self.assertEqual(nxt.get('track',{}).get('filename'),t2.name)
        self.assertIn('/api/music/stream',nxt.get('url',''))

        # Clearing playback explicitly stops active track
        status,_,raw=self.request(port,'POST','/api/music/state',body=json.dumps({'playing':False,'track':None,'explicit':True}),headers=headers)
        self.assertEqual(status,200)
        self.assertFalse(elo_music.is_playing())
        self.assertNotIn('Second Song',elo_tools.get_current_song_info())

    def test_static_directory_link_cannot_escape_dist_for_get_head_or_index(self):
        port=self.server(True);dist=Path(self.temp.name)/'dist'
        private=Path(self.temp.name)/'private';private.mkdir()
        (private/'secret.txt').write_text('private-static-fixture')
        (private/'index.html').write_text('private-static-index')
        link=dist/'escape'
        try:directory_link(link,private,Path(self.temp.name))
        except OSError:self.skipTest('Temporary symlink/junction unavailable')
        for path in ('/escape/secret.txt','/escape/','/escape'):
            for method in ('GET','HEAD'):
                status,_,body=self.request(port,method,path)
                self.assertEqual(status,403,(method,path));self.assertNotIn(b'private-static',body)
        self.assertEqual(self.request(port,path='/')[0],200)

    def test_open_external_url_prefers_non_edge_default_or_chrome_and_validates_allowlist(self):
        for front in (False, True):
            port = self.server(front)
            origin = f'http://127.0.0.1:{port}'
            headers = {'Origin': origin, 'Content-Type': 'application/json'}

            # External origin rejected
            st_ext, _, _ = self.request(
                port, 'POST', '/api/open-external-url',
                body='{"url":"https://aistudio.google.com/apikey"}',
                headers={'Origin': 'https://evil.example', 'Content-Type': 'application/json'},
            )
            self.assertEqual(st_ext, 403)

            # Disallowed schemes and hosts rejected
            for bad_url in ('', 'http://aistudio.google.com/apikey', 'https://evil.example/apikey', 'file:///C:/Windows/win.ini', 'javascript:alert(1)'):
                st_bad, _, _ = self.request(
                    port, 'POST', '/api/open-external-url',
                    body=json.dumps({'url': bad_url}), headers=headers,
                )
                self.assertEqual(st_bad, 400, (front, bad_url))

            # Allowed Google AI Studio URL works even with all permissions=False
            with patch.object(self.ws, '_open_external_url', return_value='Google Chrome') as mocked_open:
                st_ok, _, raw = self.request(
                    port, 'POST', '/api/open-external-url',
                    body=json.dumps({'url': 'https://aistudio.google.com/apikey'}),
                    headers=headers,
                )
                self.assertEqual(st_ok, 200)
                payload = json.loads(raw)
                self.assertTrue(payload.get('ok'))
                self.assertEqual(payload.get('browser'), 'Google Chrome')
                mocked_open.assert_called_once_with('https://aistudio.google.com/apikey')

    def test_open_external_url_helper_honors_non_edge_default_and_falls_back_from_edge_to_chrome(self):
        url = 'https://aistudio.google.com/apikey'
        with patch('elo_tools._check_recent_launch_guard', return_value=None):
            # 1. Explicit non-Edge default browser (e.g. Firefox or Chrome as system default) -> webbrowser.open
            with patch.object(self.ws.os, 'name', 'nt'), \
                 patch.object(self.ws, '_windows_default_https_progid', return_value='FirefoxURL-123'), \
                 patch('webbrowser.open', return_value=True) as wb_open:
                chosen = self.ws._open_external_url(url)
                self.assertEqual(chosen, 'Navegador Padrão do Sistema')
                wb_open.assert_called_once_with(url, new=2)

            # 2. Windows default still Edge (MSEdgeHTM) + Chrome installed -> opens Chrome directly
            with patch.object(self.ws.os, 'name', 'nt'), \
                 patch.object(self.ws, '_windows_default_https_progid', return_value='MSEdgeHTM'), \
                 patch('elo_tools.find_chrome_executable', return_value=r'C:\Program Files\Google\Chrome\Application\chrome.exe'), \
                 patch.object(self.ws.os.path, 'isfile', return_value=True), \
                 patch('subprocess.Popen') as popen_mock:
                chosen = self.ws._open_external_url(url)
                self.assertEqual(chosen, 'Google Chrome')
                popen_mock.assert_called_once()
                self.assertEqual(popen_mock.call_args[0][0], [r'C:\Program Files\Google\Chrome\Application\chrome.exe', url])

            # 3. Windows default Edge + Chrome absent -> falls back to webbrowser.open
            with patch.object(self.ws.os, 'name', 'nt'), \
                 patch.object(self.ws, '_windows_default_https_progid', return_value='MSEdgeHTM'), \
                 patch('elo_tools.find_chrome_executable', return_value=None), \
                 patch('webbrowser.open', return_value=True) as wb_open:
                chosen = self.ws._open_external_url(url)
                self.assertEqual(chosen, 'Navegador Padrão do Sistema')
                wb_open.assert_called_once_with(url, new=2)

if __name__ == '__main__':unittest.main()
