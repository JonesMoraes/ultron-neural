"""MET Norway forecast core. No credentials, geolocation or automatic polling.

Integration with the agent tool is a separate step. Values are model forecasts,
not readings from a local sensor. Upstream data: CC BY 4.0, MET Norway.
"""
from datetime import datetime
from decimal import Decimal, ROUND_DOWN
from email.utils import parsedate_to_datetime
import math
import json
import threading
import time
from urllib.parse import urljoin, urlsplit

ENDPOINT = 'https://api.met.no/weatherapi/locationforecast/2.0/compact'
LICENSE_URL = 'https://creativecommons.org/licenses/by/4.0/'


def _number(value, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value if math.isfinite(value) and low <= value <= high else None


def forecast_url(latitude, longitude):
    values = []
    for value, limit in ((latitude, 90), (longitude, 180)):
        if _number(value, -limit, limit) is None:
            raise ValueError('Coordenadas inválidas.')
        values.append(format(Decimal(str(value)).quantize(Decimal('0.0001'),
                                                          rounding=ROUND_DOWN), 'f'))
    return f'{ENDPOINT}?lat={values[0]}&lon={values[1]}'


def _timestamp(value):
    if not isinstance(value, str):
        raise ValueError('Horário da previsão inválido.')
    dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if dt.tzinfo is None:
        raise ValueError('Horário da previsão sem fuso.')
    return dt.timestamp()


def parse_forecast(raw, *, now):
    """Select the latest model interval at/before now, or the first upcoming one."""
    try:
        props = raw['properties']
        meta = props['meta']
        units = meta['units']
        _timestamp(meta['updated_at'])
        rows = sorted(((_timestamp(row['time']), row) for row in props['timeseries']),
                      key=lambda item: item[0])
        if not rows or now < rows[0][0] - 3600 or now >= rows[-1][0] + 3600:
            raise ValueError('Previsão fora da janela disponível.')
        eligible = [row for stamp, row in rows if stamp <= now]
        row = eligible[-1] if eligible else rows[0][1]
        details = row['data']['instant']['details']
        period = row['data'].get('next_1_hours', {})
        symbol = period.get('summary', {}).get('symbol_code')
        if not isinstance(symbol, str) or len(symbol) > 80:
            symbol = None
        temp = _number(details.get('air_temperature'), -100, 70) if units.get('air_temperature') == 'celsius' else None
        wind = _number(details.get('wind_speed'), 0, 200) if units.get('wind_speed') == 'm/s' else None
        humidity = _number(details.get('relative_humidity'), 0, 100) if units.get('relative_humidity') == '%' else None
        rain = _number(period.get('details', {}).get('precipitation_amount'), 0, 1000) if units.get('precipitation_amount') == 'mm' else None
        return {'temp_c': temp, 'wind_kmh': round(wind * 3.6, 1) if wind is not None else None,
                'humidity': humidity, 'rain_mm': rain, 'symbol_code': symbol,
                'feels_like_c': None, 'rain_prob': None, 'temp_min': None, 'temp_max': None,
                'source': 'MET Norway', 'source_url': 'https://www.met.no/',
                'license_url': LICENSE_URL, 'data_kind': 'forecast',
                'forecast_at': row['time'], 'updated_at': meta['updated_at']}
    except (KeyError, TypeError, IndexError, AttributeError, OverflowError):
        raise ValueError('Resposta meteorológica inválida.') from None


class WeatherUnavailable(Exception):
    """Safe failure without upstream payloads, private paths or credentials."""


def _http_time(value):
    try:
        return parsedate_to_datetime(value).timestamp()
    except (ValueError, TypeError, AttributeError, OverflowError):
        return None


class WeatherClient:
    """On-demand, bounded in-memory cache; no background updater or GPS/IP lookup.

    Caller must supply their application's real public contact identification.
    A single client should be shared by both agents. Persistence is not implemented.
    """
    def __init__(self, user_agent, *, request=None, clock=time.time):
        if (not isinstance(user_agent, str) or len(user_agent) > 300
                or any(ord(char) < 32 for char in user_agent)
                or not ('https://' in user_agent or '@' in user_agent)):
            raise ValueError('Informe identificação e contato público do aplicativo.')
        if request is None:
            import requests
            session = requests.Session()
            request = session.get
        self._request = request
        self._clock = clock
        self._identity = user_agent
        self._cache = {}
        self._blocked_until = 0
        self._lock = threading.Lock()

    def get(self, latitude, longitude):
        url = forecast_url(latitude, longitude)
        with self._lock:
            now = self._clock()
            entry = self._cache.get(url)
            if entry and now < entry['expires']:
                return self._result(entry, now)
            if now < self._blocked_until:
                raise WeatherUnavailable('Serviço meteorológico temporariamente indisponível.')
            headers = {'User-Agent': self._identity, 'Accept': 'application/json',
                       'Accept-Encoding': 'gzip, deflate'}
            if entry and entry['modified']:
                headers['If-Modified-Since'] = entry['modified']
            response = None
            try:
                request_url = url
                for hop in range(3):
                    response = self._request(request_url, headers=headers, timeout=(3, 6),
                                             stream=True, allow_redirects=False)
                    if response.status_code not in (301, 302, 303, 307, 308):
                        break
                    target = urljoin(request_url, response.headers.get('Location', ''))
                    parts = urlsplit(target)
                    if (hop == 2 or parts.scheme != 'https' or parts.hostname != 'api.met.no'
                            or parts.port not in (None, 443) or parts.username is not None
                            or parts.password is not None or not parts.path.startswith('/weatherapi/')):
                        raise ValueError('Redirecionamento não permitido.')
                    if hasattr(response, 'close'):
                        try:
                            response.close()
                        except Exception:
                            pass
                    response = None
                    request_url = target
                status = response.status_code
                if status == 429:
                    delay = response.headers.get('Retry-After')
                    try:
                        delay = float(delay)
                    except (TypeError, ValueError):
                        delay = max(60, (_http_time(delay) or now) - now)
                    if not math.isfinite(delay):
                        delay = 60
                    self._blocked_until = now + max(60, delay)
                    raise WeatherUnavailable('Serviço meteorológico limitou as consultas.')
                expires = _http_time(response.headers.get('Expires'))
                expires = expires if expires and expires > now else now + 60
                if status == 304 and entry:
                    entry = dict(entry, expires=expires)
                elif status in (200, 203):
                    body = bytearray()
                    for chunk in response.iter_content(chunk_size=65536):
                        if len(body) + len(chunk) > 1024 * 1024:
                            raise ValueError('Resposta muito grande.')
                        body.extend(chunk)
                    raw = json.loads(body)
                    parse_forecast(raw, now=now)
                    modified = response.headers.get('Last-Modified')
                    if _http_time(modified) is None:
                        modified = None
                    entry = {'raw': raw, 'expires': expires, 'modified': modified,
                             'deprecated': status == 203, 'retrieved_at': now}
                else:
                    raise ValueError('Status não suportado.')
                result = self._result(entry, now)
                if url not in self._cache and len(self._cache) >= 64:
                    self._cache.pop(next(iter(self._cache)))
                self._cache[url] = entry
                return result
            except WeatherUnavailable:
                raise
            except Exception:
                self._blocked_until = now + 60
                raise WeatherUnavailable('Não foi possível obter uma previsão válida.') from None
            finally:
                if response is not None and hasattr(response, 'close'):
                    try:
                        response.close()
                    except Exception:
                        # Cleanup must not replace a sanitized result/error.
                        pass

    @staticmethod
    def _result(entry, now):
        try:
            result = parse_forecast(entry['raw'], now=now)
        except ValueError:
            raise WeatherUnavailable('Previsão fora da janela disponível.') from None
        return dict(result, retrieved_at=entry['retrieved_at'],
                    deprecated=entry['deprecated'], stale=False)
