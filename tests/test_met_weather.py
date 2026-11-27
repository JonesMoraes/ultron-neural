import copy
import json
import gzip
import io
import importlib.util
from pathlib import Path
import unittest
from types import SimpleNamespace

APP = Path(__file__).resolve().parents[1]


def forecast():
    return {'properties': {'meta': {'updated_at': '2026-10-01T03:00:00Z',
        'units': {'air_temperature': 'celsius', 'wind_speed': 'm/s',
                  'relative_humidity': '%'}}, 'timeseries': [
        {'time': '2026-10-01T04:00:00Z', 'data': {
            'instant': {'details': {'air_temperature': 20, 'wind_speed': 5,
                                    'relative_humidity': 70}},
            'next_1_hours': {'summary': {'symbol_code': 'clearsky_night'},
                             'details': {'precipitation_amount': 0}}}},
        {'time': '2026-10-01T05:00:00Z', 'data': {
            'instant': {'details': {'air_temperature': 21}}}}]}}


class MetWeatherTests(unittest.TestCase):
    def setUp(self):
        path = APP / 'met_weather.py'
        self.assertTrue(path.exists(), 'Núcleo MET Norway ausente')
        spec = importlib.util.spec_from_file_location('met_weather', path)
        self.met = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.met)

    def client(self, responses, clock):
        def request(url, **options):
            self.assertTrue(url.startswith('https://api.met.no/weatherapi/'))
            self.assertEqual(options['timeout'], (3, 6))
            self.assertEqual(options['headers']['User-Agent'], 'TestApp/1 https://example.org/contact')
            return responses.pop(0)(options['headers'])
        self.assertTrue(hasattr(self.met, 'WeatherClient'), 'Cliente cache MET ausente')
        return self.met.WeatherClient('TestApp/1 https://example.org/contact',
                                     request=request, clock=lambda: clock[0])

    def test_transport_streams_and_never_follows_redirect_to_other_host(self):
        options_seen = {}
        def request(url, **options):
            options_seen.update(options)
            return SimpleNamespace(status_code=302, headers={'Location': 'https://other.example/'})
        client = self.met.WeatherClient('TestApp/1 https://example.org/contact',
            request=request, clock=lambda: 1790829000)
        with self.assertRaises(self.met.WeatherUnavailable):
            client.get(0, 0)
        self.assertIs(options_seen.get('allow_redirects'), False)
        self.assertIs(options_seen.get('stream'), True)

    def test_oversized_stream_stops_without_consuming_remaining_body(self):
        consumed = []
        closed = []
        def chunks(chunk_size):
            for i in range(1000):
                consumed.append(i)
                yield b'x' * 65536
        response = SimpleNamespace(status_code=200, headers={}, content=b'{}',
            json=forecast, iter_content=chunks, close=lambda: closed.append(True))
        client = self.met.WeatherClient('TestApp/1 https://example.org/contact',
            request=lambda *a, **k: response, clock=lambda: 1790829000)
        with self.assertRaises(self.met.WeatherUnavailable):
            client.get(0, 0)
        self.assertEqual(len(consumed), 17)
        self.assertEqual(closed, [True])

    def test_https_redirect_inside_met_api_is_followed_and_closed(self):
        seen, closed = [], []
        responses = [SimpleNamespace(status_code=307,
            headers={'Location': '/weatherapi/locationforecast/2.0/compact?lat=0&lon=0'},
            close=lambda: closed.append('redirect')),
            SimpleNamespace(status_code=200, headers={},
                iter_content=lambda **k: iter([json.dumps(forecast()).encode()]),
                close=lambda: closed.append('forecast'))]
        def request(url, **options):
            seen.append(url)
            self.assertIs(options['allow_redirects'], False)
            return responses.pop(0)
        client = self.met.WeatherClient('TestApp/1 https://example.org/contact',
            request=request, clock=lambda: 1790829000)
        self.assertEqual(client.get(0, 0)['temp_c'], 20)
        self.assertEqual(seen[-1], 'https://api.met.no/weatherapi/locationforecast/2.0/compact?lat=0&lon=0')
        self.assertEqual(closed, ['redirect', 'forecast'])

    def test_redirect_loop_is_bounded_and_unsafe_targets_are_never_contacted(self):
        for target in ('http://api.met.no/weatherapi/x', 'https://evil.example/weatherapi/x',
                       'https://user:pass@api.met.no/weatherapi/x',
                       'https://api.met.no:444/weatherapi/x',
                       'https://api.met.no/weatherapi/loop'):
            with self.subTest(target=target):
                seen = []
                def request(url, **options):
                    seen.append(url)
                    return SimpleNamespace(status_code=302, headers={'Location': target})
                client = self.met.WeatherClient('TestApp/1 https://example.org/contact',
                    request=request, clock=lambda: 1790829000)
                with self.assertRaises(self.met.WeatherUnavailable):
                    client.get(0, 0)
                self.assertEqual(len(seen), 3 if target.endswith('/loop') else 1)

    def test_close_failure_cannot_leak_private_exception_or_replace_safe_error(self):
        def close():
            raise RuntimeError('private-contact-token')
        response = SimpleNamespace(status_code=500, headers={}, close=close)
        client = self.met.WeatherClient('TestApp/1 https://example.org/contact',
            request=lambda *a, **k: response, clock=lambda: 1790829000)
        with self.assertRaises(self.met.WeatherUnavailable) as error:
            client.get(0, 0)
        self.assertNotIn('private-contact-token', str(error.exception))

    def test_real_requests_response_decodes_gzip_and_caps_decompressed_bytes(self):
        from requests import Response
        from urllib3.response import HTTPResponse
        for oversized in (False, True):
            with self.subTest(oversized=oversized):
                response = Response()
                response.status_code = 200
                encoded = gzip.compress(b'x' * (1024 * 1024 + 1) if oversized
                    else json.dumps(forecast()).encode())
                response.raw = HTTPResponse(body=io.BytesIO(encoded),
                    headers={'Content-Encoding': 'gzip'}, preload_content=False)
                client = self.met.WeatherClient('TestApp/1 https://example.org/contact',
                    request=lambda *a, **k: response, clock=lambda: 1790829000)
                if oversized:
                    with self.assertRaises(self.met.WeatherUnavailable):
                        client.get(0, 0)
                else:
                    self.assertEqual(client.get(0, 0)['temp_c'], 20)
                self.assertTrue(response.raw.closed)

    def test_identified_request_and_expires_cache_return_independent_values(self):
        clock = [1790829000]
        responses = [lambda headers: SimpleNamespace(status_code=200,
            headers={'Expires': 'Thu, 01 Oct 2026 05:00:00 GMT',
                     'Last-Modified': 'Thu, 01 Oct 2026 03:00:00 GMT'},
            content=b'{}', json=forecast,
            iter_content=lambda **k: iter([json.dumps(forecast()).encode()]))]
        client = self.client(responses, clock)
        first = client.get(-23.55, -46.63)
        first['temp_c'] = 999
        clock[0] += 10
        self.assertEqual(client.get(-23.55, -46.63)['temp_c'], 20)

    def test_not_modified_uses_exact_last_modified_without_body_read(self):
        clock = [1790829000]
        def revalidate(headers):
            self.assertEqual(headers['If-Modified-Since'], 'Thu, 01 Oct 2026 03:00:00 GMT')
            return SimpleNamespace(status_code=304,
                headers={'Expires': 'Thu, 01 Oct 2026 04:50:00 GMT'})
        responses = [lambda headers: SimpleNamespace(status_code=200,
            headers={'Expires': 'Thu, 01 Oct 2026 04:31:00 GMT',
                     'Last-Modified': 'Thu, 01 Oct 2026 03:00:00 GMT'},
            content=b'{}', json=forecast,
            iter_content=lambda **k: iter([json.dumps(forecast()).encode()])), revalidate]
        client = self.client(responses, clock)
        client.get(0, 0)
        clock[0] += 61
        self.assertEqual(client.get(0, 0)['temp_c'], 20)
        self.assertEqual(client.get(0, 0)['source'], 'MET Norway')

    def test_rate_limit_prevents_immediate_retry_without_exposing_response(self):
        clock = [1790829000]
        responses = [lambda headers: SimpleNamespace(status_code=429,
            headers={'Retry-After': '120'}, content=b'private-token')]
        client = self.client(responses, clock)
        for _ in range(2):
            with self.assertRaises(self.met.WeatherUnavailable) as error:
                client.get(0, 0)
            self.assertNotIn('private-token', str(error.exception))
        self.assertEqual(responses, [])

    def test_missing_identification_and_invalid_body_do_not_trigger_success(self):
        self.assertTrue(hasattr(self.met, 'WeatherClient'), 'Cliente cache MET ausente')
        for identity in ['', 'python-requests', 'App\nhttps://example.org']:
            with self.assertRaises(ValueError):
                self.met.WeatherClient(identity)
        clock = [1790829000]
        responses = [lambda headers: SimpleNamespace(status_code=200, headers={},
            content=b'{}', json=lambda: {'private': 'not-a-forecast'},
            iter_content=lambda **k: iter([b'{"private":"not-a-forecast"}']))]
        client = self.client(responses, clock)
        with self.assertRaises(self.met.WeatherUnavailable):
            client.get(0, 0)

    def test_coordinates_are_bounded_and_truncated_for_cache_key(self):
        self.assertEqual(self.met.forecast_url(-23.550567, -46.633389),
            'https://api.met.no/weatherapi/locationforecast/2.0/compact?lat=-23.5505&lon=-46.6333')
        for lat, lon in [(91, 0), (0, -181), (True, 0), (float('nan'), 0),
                         (0, float('inf')), ('private', 0)]:
            with self.subTest(lat=lat, lon=lon), self.assertRaises(ValueError):
                self.met.forecast_url(lat, lon)

    def test_prevision_has_time_source_units_and_no_fabricated_measurements(self):
        result = self.met.parse_forecast(forecast(), now=1790829000)
        self.assertEqual(result['temp_c'], 20)
        self.assertEqual(result['wind_kmh'], 18)
        self.assertEqual(result['forecast_at'], '2026-10-01T04:00:00Z')
        self.assertEqual(result['updated_at'], '2026-10-01T03:00:00Z')
        self.assertEqual(result['source'], 'MET Norway')
        self.assertEqual(result['data_kind'], 'forecast')
        self.assertIsNone(result['feels_like_c'])
        self.assertIsNone(result['rain_prob'])
        self.assertIsNone(result['temp_min'])

    def test_invalid_values_units_and_outdated_horizon_do_not_become_zero(self):
        raw = forecast()
        raw['properties']['timeseries'][0]['data']['instant']['details']['air_temperature'] = True
        raw['properties']['meta']['units']['wind_speed'] = 'mph'
        result = self.met.parse_forecast(raw, now=1790829000)
        self.assertIsNone(result['temp_c'])
        self.assertIsNone(result['wind_kmh'])
        with self.assertRaises(ValueError):
            self.met.parse_forecast(forecast(), now=1791000000)
        with self.assertRaises(ValueError):
            self.met.parse_forecast({'properties': {'timeseries': []}}, now=1790829000)


if __name__ == '__main__':
    unittest.main()
