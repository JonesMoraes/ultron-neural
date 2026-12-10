"""Shared MET adapter; dynamic geocoding for any requested city with MET Norway + Open-Meteo + Google Search Weather."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import json
import math
import os
import re
import sys
import threading
import time
import unicodedata
import urllib.parse
import urllib.request
import met_weather
from met_weather import WeatherClient

_lock = threading.Lock()
_client = None
_identity = None
_GEOCODE_CACHE = {}
_OPEN_METEO_CACHE: dict[tuple[str, str], tuple[float, dict]] = {}
_GOOGLE_WEATHER_CACHE: dict[tuple[str, str, str], tuple[float, str]] = {}
_CACHE_TTL_SEC = 900.0  # 15 minutos


_BR_UF_NAMES = {
    'ac': 'acre',
    'al': 'alagoas',
    'ap': 'amapa',
    'am': 'amazonas',
    'ba': 'bahia',
    'ce': 'ceara',
    'df': 'distrito federal',
    'es': 'espirito santo',
    'go': 'goias',
    'ma': 'maranhao',
    'mt': 'mato grosso',
    'ms': 'mato grosso do sul',
    'mg': 'minas gerais',
    'pa': 'para',
    'pb': 'paraiba',
    'pr': 'parana',
    'pe': 'pernambuco',
    'pi': 'piaui',
    'rj': 'rio de janeiro',
    'rn': 'rio grande do norte',
    'rs': 'rio grande do sul',
    'ro': 'rondonia',
    'rr': 'roraima',
    'sc': 'santa catarina',
    'sp': 'sao paulo',
    'se': 'sergipe',
    'to': 'tocantins',
}

_WEEKDAY_NAMES_PT = [
    'segunda-feira',
    'terça-feira',
    'quarta-feira',
    'quinta-feira',
    'sexta-feira',
    'sábado',
    'domingo',
]

_WEEKDAY_KEYWORDS = {
    'segunda': 0,
    'terca': 1,
    'quarta': 2,
    'quinta': 3,
    'sexta': 4,
    'sabado': 5,
    'domingo': 6,
}

_MONTH_KEYWORDS = {
    'janeiro': 1, 'jan': 1,
    'fevereiro': 2, 'fev': 2,
    'marco': 3, 'mar': 3,
    'abril': 4, 'abr': 4,
    'maio': 5, 'mai': 5,
    'junho': 6, 'jun': 6,
    'julho': 7, 'jul': 7,
    'agosto': 8, 'ago': 8,
    'setembro': 9, 'set': 9,
    'outubro': 10, 'out': 10,
    'novembro': 11, 'nov': 11,
    'dezembro': 12, 'dez': 12,
}

# WMO Weather interpretation codes (Open-Meteo) -> (symbol_code_like_met, condition_pt)
_WMO_TO_MET_SYMBOL = {
    0: 'clearsky_day',
    1: 'fair_day',
    2: 'partlycloudy_day',
    3: 'cloudy',
    45: 'fog',
    48: 'fog',
    51: 'lightrain',
    53: 'lightrain',
    55: 'rain',
    56: 'sleet',
    57: 'sleet',
    61: 'lightrain',
    63: 'rain',
    65: 'heavyrain',
    66: 'sleet',
    67: 'sleet',
    71: 'snow',
    73: 'snow',
    75: 'snow',
    77: 'snow',
    80: 'rainshowers_day',
    81: 'rainshowers_day',
    82: 'heavyrain',
    85: 'snow',
    86: 'snow',
    95: 'thunder',
    96: 'thunder',
    99: 'thunder',
}


def _local_now() -> datetime:
    return datetime.now().astimezone()


def _is_test_runtime() -> bool:
    return os.environ.get('ELO_TEST_MODE') == '1' or 'unittest' in sys.modules


def _normalized(value):
    return ''.join(c for c in unicodedata.normalize('NFKD', value.strip().casefold())
                   if not unicodedata.combining(c))


def _canonical_state(value: str) -> str:
    norm = _normalized(value or '')
    return _BR_UF_NAMES.get(norm, norm)


def _state_matches(left: str, right: str) -> bool:
    c_left = _canonical_state(left)
    c_right = _canonical_state(right)
    if not c_left or not c_right:
        return False
    return c_left == c_right or c_left in c_right or c_right in c_left


def _split_location_and_state(location: str, state: str) -> tuple[str, str]:
    clean_loc = re.sub(r'\s+', ' ', (location or '').strip())
    clean_state = re.sub(r'\s+', ' ', (state or '').strip())
    clean_loc = re.sub(
        r'^(?:na\s+cidade\s+de|da\s+cidade\s+de|cidade\s+de|em|no|na|para)\s+',
        '',
        clean_loc,
        flags=re.IGNORECASE,
    ).strip()

    if not clean_state:
        for sep in (',', ' - ', ' / ', '|'):
            if sep in clean_loc:
                parts = [part.strip() for part in clean_loc.split(sep) if part.strip()]
                if len(parts) >= 2:
                    clean_loc = parts[0]
                    clean_state = parts[1]
                    break

    if not clean_state:
        tokens = clean_loc.split()
        if len(tokens) >= 2:
            tail = _normalized(tokens[-1])
            if tail in _BR_UF_NAMES:
                clean_state = tokens[-1].upper()
                clean_loc = ' '.join(tokens[:-1]).strip()

    return clean_loc, clean_state


def _format_date_pt(iso_date: str, today_iso: str) -> str:
    try:
        dt = datetime.strptime(iso_date, '%Y-%m-%d')
        today_dt = datetime.strptime(today_iso, '%Y-%m-%d')
        delta = (dt - today_dt).days
        weekday = _WEEKDAY_NAMES_PT[dt.weekday()]
        ddmm = dt.strftime('%d/%m')
        if delta == 0:
            return f'hoje ({weekday}, {ddmm})'
        if delta == 1:
            return f'amanhã ({weekday}, {ddmm})'
        if delta == 2:
            return f'depois de amanhã ({weekday}, {ddmm})'
        return f'{weekday} ({ddmm})'
    except Exception:
        return iso_date


def resolve_target_days(day_query: str = '', now_dt: datetime | None = None) -> dict:
    """Resolve expressões naturais de data em português ('hoje', 'amanhã', 'domingo', 'dia 25', 'próximos 3 dias')
    para datas ISO exatas YYYY-MM-DD."""
    base = now_dt or _local_now()
    today = base.date()
    today_iso = today.isoformat()
    norm = _normalized(day_query or '')
    norm = re.sub(r'\s+', ' ', norm).strip()

    if not norm or norm in ('hoje', 'agora', 'atual', 'hoje mesmo', 'today', 'now'):
        return {'mode': 'today', 'dates': [today_iso], 'label': _format_date_pt(today_iso, today_iso)}

    if 'depois de amanha' in norm:
        target = (today + timedelta(days=2)).isoformat()
        return {'mode': 'single_day', 'dates': [target], 'label': _format_date_pt(target, today_iso)}

    if 'amanha' in norm or norm == 'tomorrow':
        target = (today + timedelta(days=1)).isoformat()
        return {'mode': 'single_day', 'dates': [target], 'label': _format_date_pt(target, today_iso)}

    if 'fim de semana' in norm or 'final de semana' in norm:
        sat_delta = (5 - today.weekday()) % 7
        sun_delta = (6 - today.weekday()) % 7
        if today.weekday() == 6:
            dates = [today_iso]
        else:
            sat = today + timedelta(days=sat_delta)
            sun = today + timedelta(days=sun_delta if sun_delta >= sat_delta else sat_delta + 1)
            dates = [sat.isoformat(), sun.isoformat()]
        return {'mode': 'multi_day', 'dates': dates, 'label': 'fim de semana'}

    # Multi-day explicit count: "próximos 3 dias", "proximos 5 dias", "5 dias"
    m_count = re.search(r'(?:proxim[oa]s?|para\s+os)?\s*(\d+)\s*dias?', norm)
    if m_count:
        n = max(1, min(7, int(m_count.group(1))))
        dates = [(today + timedelta(days=i)).isoformat() for i in range(n)]
        return {'mode': 'multi_day' if n > 1 else 'today', 'dates': dates, 'label': f'próximos {n} dias'}

    if any(tok in norm for tok in ('proximos dias', 'semana', 'proxima semana', 'esta semana', 'essa semana')):
        n = 7 if 'semana' in norm else 5
        dates = [(today + timedelta(days=i)).isoformat() for i in range(n)]
        return {'mode': 'multi_day', 'dates': dates, 'label': f'próximos {n} dias'}

    # Explicit ISO date: YYYY-MM-DD
    m_iso = re.search(r'\b(20\d{2})-(\d{1,2})-(\d{1,2})\b', norm)
    if m_iso:
        try:
            dt = datetime(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))).date()
            iso = dt.isoformat()
            mode = 'today' if iso == today_iso else 'single_day'
            return {'mode': mode, 'dates': [iso], 'label': _format_date_pt(iso, today_iso)}
        except ValueError:
            pass

    # Explicit DD/MM(/YYYY)
    m_dmy = re.search(r'\b(\d{1,2})/(\d{1,2})(?:/(20\d{2}))?\b', norm)
    if m_dmy:
        d_num, m_num = int(m_dmy.group(1)), int(m_dmy.group(2))
        y_num = int(m_dmy.group(3)) if m_dmy.group(3) else today.year
        try:
            dt = datetime(y_num, m_num, d_num).date()
            if not m_dmy.group(3) and dt < today:
                dt = datetime(y_num + 1, m_num, d_num).date()
            iso = dt.isoformat()
            mode = 'today' if iso == today_iso else 'single_day'
            return {'mode': mode, 'dates': [iso], 'label': _format_date_pt(iso, today_iso)}
        except ValueError:
            pass

    # Explicit "dia 25 de novembro" or "25 de novembro"
    m_dm_name = re.search(r'(?:dia\s+)?(\d{1,2})\s+de\s+([a-z]+)', norm)
    if m_dm_name and m_dm_name.group(2) in _MONTH_KEYWORDS:
        d_num = int(m_dm_name.group(1))
        m_num = _MONTH_KEYWORDS[m_dm_name.group(2)]
        try:
            dt = datetime(today.year, m_num, d_num).date()
            if dt < today:
                dt = datetime(today.year + 1, m_num, d_num).date()
            iso = dt.isoformat()
            mode = 'today' if iso == today_iso else 'single_day'
            return {'mode': mode, 'dates': [iso], 'label': _format_date_pt(iso, today_iso)}
        except ValueError:
            pass

    # Weekday name: "domingo", "segunda-feira", "terça", etc.
    for kw, wd_idx in _WEEKDAY_KEYWORDS.items():
        if re.search(rf'\b{kw}(?:\s*-?\s*feira)?\b', norm):
            delta = (wd_idx - today.weekday()) % 7
            if delta == 0 and ('proxim' in norm or 'que vem' in norm):
                delta = 7
            target = (today + timedelta(days=delta)).isoformat()
            mode = 'today' if delta == 0 else 'single_day'
            return {'mode': mode, 'dates': [target], 'label': _format_date_pt(target, today_iso)}

    # Explicit "dia 25"
    m_day_only = re.search(r'\bdia\s+(\d{1,2})\b', norm)
    if m_day_only:
        d_num = int(m_day_only.group(1))
        if 1 <= d_num <= 31:
            y_num, m_num = today.year, today.month
            for _ in range(3):
                try:
                    dt = datetime(y_num, m_num, d_num).date()
                    if dt >= today:
                        iso = dt.isoformat()
                        mode = 'today' if iso == today_iso else 'single_day'
                        return {'mode': mode, 'dates': [iso], 'label': _format_date_pt(iso, today_iso)}
                except ValueError:
                    pass
                m_num += 1
                if m_num > 12:
                    m_num = 1
                    y_num += 1

    return {'mode': 'today', 'dates': [today_iso], 'label': _format_date_pt(today_iso, today_iso)}


def _fetch_open_meteo_results(query: str) -> list[dict]:
    url = f"https://geocoding-api.open-meteo.com/v1/search?name={urllib.parse.quote(query)}&count=20&language=pt&format=json"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "EloCommercial/2.0 (weather geocoding; Jones Moraes; https://github.com/JonesMoraes/ultron-neural)"}
    )
    with urllib.request.urlopen(req, timeout=4) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        results = data.get("results")
        return results if isinstance(results, list) else []


def _fetch_nominatim_results(query: str) -> list[dict]:
    url = f"https://nominatim.openstreetmap.org/search?q={urllib.parse.quote(query)}&format=json&addressdetails=1&limit=10&accept-language=pt"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "EloCommercial/2.0 (Jones Moraes; https://github.com/JonesMoraes/ultron-neural)"}
    )
    with urllib.request.urlopen(req, timeout=4) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        if not isinstance(data, list):
            return []
        converted = []
        for entry in data:
            try:
                addr = entry.get("address") if isinstance(entry.get("address"), dict) else {}
                city_name = (
                    addr.get("city")
                    or addr.get("town")
                    or addr.get("municipality")
                    or addr.get("village")
                    or str(entry.get("name") or "").strip()
                )
                converted.append({
                    "name": city_name or query,
                    "admin1": str(addr.get("state") or "").strip(),
                    "country": str(addr.get("country") or "").strip(),
                    "country_code": str(addr.get("country_code") or "").upper(),
                    "latitude": float(entry["lat"]),
                    "longitude": float(entry["lon"]),
                    "population": float(entry.get("importance") or 0) * 100000,
                })
            except Exception:
                continue
        return converted


def city_choices(query: str) -> list[dict]:
    """Opções de cidade para confirmação explícita no painel de localização."""
    city, region = _split_location_and_state(query, "")
    def options(rows):
        found = {}
        for row in rows:
            name = str(row.get("name") or "").strip()
            state = str(row.get("admin1") or "").strip()
            country = str(row.get("country_code") or "").upper()
            if not name or not re.fullmatch(r"[A-Z]{2}", country):
                continue
            if region and not (_canonical_state(region) == _canonical_state(state)
                               or _normalized(region) in (_normalized(country), _normalized(row.get("country") or ""))):
                continue
            try:
                lat, lon = float(row["latitude"]), float(row["longitude"])
            except (KeyError, TypeError, ValueError):
                continue
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                continue
            if country == "BR":
                state = next((uf.upper() for uf, full in _BR_UF_NAMES.items()
                              if full == _normalized(state)), state)
            found[(lat, lon)] = dict(city=name, state=state, country=country, latitude=lat, longitude=lon)
            if len(found) >= 8:
                break
        return list(found.values())

    try:
        matches = options(_fetch_open_meteo_results(city))
    except (OSError, ValueError):
        matches = []
    return matches or options(_fetch_nominatim_results(query))


def geocode_location(city: str, state: str = "") -> tuple[float, float, str, str, str] | None:
    """Geocode any city name into (lat, lon, city, state, country) with normalized cache and fallback."""
    clean_city, clean_state = _split_location_and_state(city, state)
    if not clean_city:
        return None

    cache_key = (_normalized(clean_city), _canonical_state(clean_state))
    if cache_key in _GEOCODE_CACHE:
        return _GEOCODE_CACHE[cache_key]

    try:
        # Query by city name first so multi-city names (e.g. Bonito) return all state candidates.
        results = _fetch_open_meteo_results(clean_city)
        if not results and clean_state:
            results = _fetch_open_meteo_results(f"{clean_city} {clean_state}".strip())
        if not results:
            results = _fetch_nominatim_results(f"{clean_city} {clean_state}".strip())
        if results:
            norm_req = _normalized(clean_city)
            def _score(cand: dict) -> tuple[int, float]:
                cand_name = _normalized(str(cand.get("name") or ""))
                exact = 1 if cand_name == norm_req else 0
                pop = float(cand.get("population") or 0)
                return (exact, pop)

            item = results[0]
            if clean_state:
                for cand in results:
                    if (_state_matches(clean_state, cand.get("admin1", ""))
                            or _state_matches(clean_state, cand.get("country", ""))
                            or _state_matches(clean_state, cand.get("country_code", ""))):
                        item = cand
                        break
            else:
                item = max(results, key=_score)

            lat = float(item["latitude"])
            lon = float(item["longitude"])
            resolved_city = item.get("name", clean_city)
            resolved_state = item.get("admin1", clean_state)
            resolved_country = item.get("country", "")
            res = (lat, lon, resolved_city, resolved_state, resolved_country)
            _GEOCODE_CACHE[cache_key] = res
            return res
    except Exception:
        pass
    return None


def _fetch_open_meteo_forecast(lat: float, lon: float) -> dict | None:
    """Consulta a Open-Meteo Forecast API (gratuita, sem chave) para probabilidade real de chuva (%)
    hora a hora e resumo diário de até 10 dias, complementando o MET Norway."""
    if _is_test_runtime():
        return None
    key = (f'{float(lat):.3f}', f'{float(lon):.3f}')
    now_m = time.monotonic()
    cached = _OPEN_METEO_CACHE.get(key)
    if cached and (now_m - cached[0]) < _CACHE_TTL_SEC:
        return cached[1]
    try:
        params = urllib.parse.urlencode({
            'latitude': f'{float(lat):.4f}',
            'longitude': f'{float(lon):.4f}',
            'hourly': 'temperature_2m,apparent_temperature,precipitation_probability,precipitation,weather_code,relative_humidity_2m,wind_speed_10m',
            'daily': 'weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max',
            'timezone': 'auto',
            'forecast_days': 10,
        })
        url = f'https://api.open-meteo.com/v1/forecast?{params}'
        req = urllib.request.Request(
            url,
            headers={'User-Agent': 'EloCommercial/2.0 (weather forecast; Jones Moraes; https://github.com/JonesMoraes/ultron-neural)'},
        )
        with urllib.request.urlopen(req, timeout=4.0) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            if isinstance(data, dict) and ('hourly' in data or 'daily' in data):
                _OPEN_METEO_CACHE[key] = (now_m, data)
                return data
    except Exception:
        pass
    return None


def _fetch_google_weather_via_gemini(display_location: str, target_label: str, target_dates: list[str]) -> str | None:
    """Consulta complementar em tempo real no Google Weather via Gemini API com Google Search Grounding.
    Mantém cache de 15 minutos e degrada silenciosamente se indisponível ou sem chave."""
    if _is_test_runtime():
        return None
    date_sig = ','.join(target_dates[:3])
    cache_key = (_normalized(display_location), _normalized(target_label), date_sig)
    now_m = time.monotonic()
    cached = _GOOGLE_WEATHER_CACHE.get(cache_key)
    if cached and (now_m - cached[0]) < _CACHE_TTL_SEC:
        return cached[1]

    try:
        import elo_config
        from google import genai
        from google.genai import types

        api_key = ''
        if hasattr(elo_config, 'get_active_api_key'):
            raw_res = elo_config.get_active_api_key()
            if isinstance(raw_res, tuple) and len(raw_res) >= 2:
                api_key = str(raw_res[1] or '').strip()
            elif isinstance(raw_res, str):
                api_key = raw_res.strip()
        if not api_key:
            api_key = (os.environ.get('GEMINI_API_KEY') or os.environ.get('GOOGLE_API_KEY') or '').strip()
        if not api_key:
            return None

        dates_text = ', '.join(target_dates[:5])
        prompt = (
            f"Consulte a previsão do tempo atual no Google para {display_location} "
            f"referente a {target_label} (data(s): {dates_text}). "
            "Responda em português brasileiro em NO MÁXIMO 2 frases curtas e objetivas contendo: "
            "temperatura atual ou prevista (mínima e máxima em °C), condição do céu, "
            "probabilidade de chuva (%) e em qual horário/período há previsão de chuva (se houver). "
            "Sem saudações nem texto extra."
        )
        client = genai.Client(api_key=api_key, http_options={'api_version': 'v1beta', 'timeout': 6000})
        from gemini_models import TEXT_MODELS
        for model_name in TEXT_MODELS:
            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        tools=[types.Tool(google_search=types.GoogleSearch())],
                        temperature=0.1,
                        max_output_tokens=180,
                    ),
                )
                txt = (getattr(resp, 'text', None) or '').strip()
                if txt:
                    clean = re.sub(r'\s+', ' ', txt)[:380]
                    _GOOGLE_WEATHER_CACHE[cache_key] = (now_m, clean)
                    return clean
            except Exception:
                continue
    except Exception:
        pass
    return None


def _compute_feels_like_c(temp_c, humidity, wind_kmh):
    """Calcula temperatura aparente de Steadman com dados reais do MET quando todos os termos estão presentes."""
    if (
        isinstance(temp_c, bool) or not isinstance(temp_c, (int, float))
        or isinstance(humidity, bool) or not isinstance(humidity, (int, float))
        or isinstance(wind_kmh, bool) or not isinstance(wind_kmh, (int, float))
    ):
        return None
    if not (math.isfinite(temp_c) and math.isfinite(humidity) and math.isfinite(wind_kmh)):
        return None
    if not (0 <= humidity <= 100 and wind_kmh >= 0):
        return None
    ws_ms = wind_kmh / 3.6
    vapor_pressure = (humidity / 100.0) * 6.105 * math.exp((17.27 * temp_c) / (237.7 + temp_c))
    apparent = temp_c + 0.33 * vapor_pressure - 0.70 * ws_ms - 4.00
    return round(apparent, 1)


def _temperature_emoji(temp_c) -> str:
    if isinstance(temp_c, bool) or not isinstance(temp_c, (int, float)) or not math.isfinite(temp_c):
        return '🌡️'
    if temp_c >= 30:
        return '🔥'
    if temp_c >= 23:
        return '☀️'
    if temp_c >= 16:
        return '🌤️'
    if temp_c <= 12:
        return '❄️'
    return '🧥'


def _describe_symbol(symbol: str, temp_emoji: str, is_day: bool | None) -> tuple[str, str, str]:
    sym = str(symbol or '').lower()
    if 'thunder' in sym:
        return 'Trovoadas previstas', 'storm', '⛈️'
    if 'snow' in sym or 'sleet' in sym:
        return 'Neve ou precipitação mista prevista', 'snow', '❄️'
    if 'heavyrain' in sym:
        icon = 'rainy_day' if is_day is True else 'rainy_night' if is_day is False else 'rain'
        return 'Chuva forte prevista', icon, '🌧️'
    if 'lightrain' in sym:
        icon = 'rainy_day' if is_day is True else 'rainy_night' if is_day is False else 'rain'
        return 'Chuva fraca prevista', icon, ('🌦️' if is_day is True else '🌧️')
    if 'rainshowers' in sym:
        icon = 'rainy_day' if is_day is True else 'rainy_night' if is_day is False else 'rain'
        return 'Pancadas de chuva previstas', icon, ('🌦️' if is_day is True else '🌧️')
    if 'rain' in sym:
        icon = 'rainy_day' if is_day is True else 'rainy_night' if is_day is False else 'rain'
        return 'Chuva prevista', icon, '🌧️'
    if sym.startswith('fog'):
        return 'Nevoeiro previsto', 'fog', '🌫️'
    if sym.startswith('clearsky'):
        icon = 'sun' if is_day is True else 'moon' if is_day is False else 'unknown'
        cond_emoji = '☀️' if is_day is True else '🌙' if is_day is False else temp_emoji
        return 'Céu limpo previsto', icon, cond_emoji
    if sym.startswith('fair'):
        icon = 'cloudy_day' if is_day is True else 'cloudy_night' if is_day is False else 'cloudy'
        cond_emoji = '🌤️' if is_day is True else '🌙' if is_day is False else '☁️'
        return 'Tempo bom com poucas nuvens', icon, cond_emoji
    if 'partlycloudy' in sym:
        icon = 'cloudy_day' if is_day is True else 'cloudy_night' if is_day is False else 'cloudy'
        cond_emoji = '⛅' if is_day is True else '☁️'
        return 'Parcialmente nublado', icon, cond_emoji
    if 'cloud' in sym:
        icon = 'cloudy_day' if is_day is True else 'cloudy_night' if is_day is False else 'cloudy'
        return 'Nublado', icon, '☁️'
    return 'Condição não informada', 'unknown', temp_emoji


def _symbol_severity(symbol: str) -> int:
    s = str(symbol or '').lower()
    if 'thunder' in s:
        return 90
    if 'heavyrain' in s:
        return 80
    if 'rainshowers' in s or 'rain' in s or 'sleet' in s or 'snow' in s:
        return 70
    if 'lightrain' in s:
        return 60
    if 'fog' in s:
        return 40
    if 'cloud' in s:
        return 30
    if 'partlycloudy' in s:
        return 20
    if 'fair' in s:
        return 10
    if 'clearsky' in s:
        return 5
    return 0


def _build_hourly_slots_for_date(
    target_iso: str,
    met_timeseries: list[dict],
    open_meteo: dict | None,
    local_tz,
) -> list[dict]:
    """Combina MET Norway (UTC -> local) e Open-Meteo (hora local) em slots ordenados por hora para target_iso."""
    slots_by_hour: dict[int, dict] = {}

    for item in met_timeseries or []:
        t_str = item.get('time')
        if not t_str:
            continue
        try:
            dt_utc = datetime.fromisoformat(t_str.replace('Z', '+00:00'))
            dt_loc = dt_utc.astimezone(local_tz)
        except Exception:
            continue
        if dt_loc.date().isoformat() != target_iso:
            continue
        hr = dt_loc.hour
        data = item.get('data') or {}
        inst = (data.get('instant') or {}).get('details') or {}
        p1 = data.get('next_1_hours') or {}
        p6 = data.get('next_6_hours') or {}
        p12 = data.get('next_12_hours') or {}
        period = p1 or p6 or p12
        sym = (period.get('summary') or {}).get('symbol_code') or ''
        rain_mm = (period.get('details') or {}).get('precipitation_amount')
        if not isinstance(rain_mm, (int, float)) or isinstance(rain_mm, bool):
            rain_mm = None
        temp = inst.get('air_temperature')
        hum = inst.get('relative_humidity')
        wind_ms = inst.get('wind_speed')
        wind_kmh = round(wind_ms * 3.6, 1) if isinstance(wind_ms, (int, float)) and not isinstance(wind_ms, bool) else None
        slots_by_hour[hr] = {
            'hour': hr,
            'time_str': f'{hr:02d}:00',
            'temp_c': float(temp) if isinstance(temp, (int, float)) and not isinstance(temp, bool) else None,
            'humidity': float(hum) if isinstance(hum, (int, float)) and not isinstance(hum, bool) else None,
            'wind_kmh': wind_kmh,
            'rain_mm': float(rain_mm) if rain_mm is not None else None,
            'rain_prob': None,
            'symbol': sym,
            'span_hours': 1 if p1 else (6 if p6 else 12),
        }

    if isinstance(open_meteo, dict) and isinstance(open_meteo.get('hourly'), dict):
        hourly = open_meteo['hourly']
        times = hourly.get('time') or []
        temps = hourly.get('temperature_2m') or []
        probs = hourly.get('precipitation_probability') or []
        precs = hourly.get('precipitation') or []
        wcodes = hourly.get('weather_code') or []
        hums = hourly.get('relative_humidity_2m') or []
        winds = hourly.get('wind_speed_10m') or []
        for idx, t_str in enumerate(times):
            if not isinstance(t_str, str) or not t_str.startswith(target_iso + 'T'):
                continue
            try:
                hr = int(t_str[11:13])
            except Exception:
                continue
            slot = slots_by_hour.setdefault(hr, {
                'hour': hr,
                'time_str': f'{hr:02d}:00',
                'temp_c': None,
                'humidity': None,
                'wind_kmh': None,
                'rain_mm': None,
                'rain_prob': None,
                'symbol': '',
                'span_hours': 1,
            })
            if idx < len(probs) and isinstance(probs[idx], (int, float)) and not isinstance(probs[idx], bool):
                slot['rain_prob'] = int(round(max(0, min(100, probs[idx]))))
            if idx < len(precs) and isinstance(precs[idx], (int, float)) and not isinstance(precs[idx], bool):
                om_mm = float(precs[idx])
                if slot['rain_mm'] is None:
                    slot['rain_mm'] = om_mm
                else:
                    slot['rain_mm'] = max(slot['rain_mm'], om_mm)
            if slot['temp_c'] is None and idx < len(temps) and isinstance(temps[idx], (int, float)):
                slot['temp_c'] = float(temps[idx])
            if slot['humidity'] is None and idx < len(hums) and isinstance(hums[idx], (int, float)):
                slot['humidity'] = float(hums[idx])
            if slot['wind_kmh'] is None and idx < len(winds) and isinstance(winds[idx], (int, float)):
                slot['wind_kmh'] = round(float(winds[idx]), 1)
            if not slot['symbol'] and idx < len(wcodes) and isinstance(wcodes[idx], int):
                slot['symbol'] = _WMO_TO_MET_SYMBOL.get(wcodes[idx], '')

    return [slots_by_hour[h] for h in sorted(slots_by_hour.keys())]


def _extract_rain_schedule(slots: list[dict], min_hour: int = 0) -> dict:
    """Identifica janelas horárias precisas de chuva, horário de pico, probabilidade máxima e acumulado."""
    filtered = [s for s in slots if s['hour'] >= min_hour]
    if not filtered:
        filtered = list(slots)

    rainy_slots = []
    max_prob = None
    total_mm = 0.0
    for s in filtered:
        prob = s.get('rain_prob')
        mm = s.get('rain_mm') or 0.0
        sym = str(s.get('symbol') or '').lower()
        if prob is not None:
            max_prob = prob if max_prob is None else max(max_prob, prob)
        if mm > 0:
            total_mm += mm
        is_rainy = (
            mm >= 0.1
            or (prob is not None and prob >= 45)
            or any(tok in sym for tok in ('rain', 'thunder', 'sleet'))
        )
        if is_rainy:
            rainy_slots.append(s)

    if not rainy_slots:
        if max_prob is not None:
            summary = f'Sem previsão de chuva no período analisado (probabilidade máxima de {max_prob}%).'
        else:
            summary = 'Sem previsão de chuva no período analisado.'
        return {
            'will_rain': False,
            'windows': [],
            'peak_hour': None,
            'max_prob': max_prob,
            'total_mm': round(total_mm, 1),
            'summary': summary,
        }

    # Agrupa horas próximas (diferença <= 2h ou span 6h) em janelas contínuas
    groups: list[list[dict]] = []
    for s in rainy_slots:
        if not groups:
            groups.append([s])
        else:
            prev = groups[-1][-1]
            gap = s['hour'] - prev['hour']
            if gap <= max(2, prev.get('span_hours', 1)):
                groups[-1].append(s)
            else:
                groups.append([s])

    windows = []
    for g in groups:
        start_h = g[0]['hour']
        last_span = max(1, min(6, int(g[-1].get('span_hours', 1))))
        end_h = min(23, g[-1]['hour'] + last_span)
        w_mm = round(sum((x.get('rain_mm') or 0.0) for x in g), 1)
        w_probs = [x['rain_prob'] for x in g if x.get('rain_prob') is not None]
        w_prob = max(w_probs) if w_probs else None
        windows.append({
            'start': f'{start_h:02d}:00',
            'end': f'{end_h:02d}:00',
            'mm': w_mm,
            'max_prob': w_prob,
        })

    peak = max(rainy_slots, key=lambda x: ((x.get('rain_mm') or 0.0), (x.get('rain_prob') or 0)))
    peak_str = peak['time_str']
    win_texts = [f"{w['start']} às {w['end']}" for w in windows[:3]]
    parts = [f"Chuva prevista entre {', '.join(win_texts)}"]
    details = [f'pico às {peak_str}']
    if max_prob is not None:
        details.append(f'probabilidade de até {max_prob}%')
    if total_mm > 0:
        details.append(f'acumulado estimado de {total_mm:.1f} mm')
    summary = f"{parts[0]} ({', '.join(details)})."

    return {
        'will_rain': True,
        'windows': windows,
        'peak_hour': peak_str,
        'max_prob': max_prob,
        'total_mm': round(total_mm, 1),
        'summary': summary,
    }


def _summarize_day_from_sources(
    target_iso: str,
    met_timeseries: list[dict],
    open_meteo: dict | None,
    local_tz,
    min_hour_for_rain: int = 0,
) -> dict | None:
    slots = _build_hourly_slots_for_date(target_iso, met_timeseries, open_meteo, local_tz)
    daily_om = {}
    if isinstance(open_meteo, dict) and isinstance(open_meteo.get('daily'), dict):
        d = open_meteo['daily']
        d_times = d.get('time') or []
        if target_iso in d_times:
            i = d_times.index(target_iso)
            for src_k, dst_k in (
                ('temperature_2m_min', 'temp_min'),
                ('temperature_2m_max', 'temp_max'),
                ('precipitation_sum', 'rain_mm'),
                ('precipitation_probability_max', 'rain_prob'),
                ('weather_code', 'weather_code'),
            ):
                arr = d.get(src_k) or []
                if i < len(arr) and arr[i] is not None and not isinstance(arr[i], bool):
                    daily_om[dst_k] = arr[i]

    if not slots and not daily_om:
        return None

    temps = [s['temp_c'] for s in slots if s.get('temp_c') is not None]
    hums = [s['humidity'] for s in slots if s.get('humidity') is not None]
    winds = [s['wind_kmh'] for s in slots if s.get('wind_kmh') is not None]

    temp_min = round(min(temps), 1) if temps else (round(float(daily_om['temp_min']), 1) if 'temp_min' in daily_om else None)
    temp_max = round(max(temps), 1) if temps else (round(float(daily_om['temp_max']), 1) if 'temp_max' in daily_om else None)
    if 'temp_min' in daily_om and temp_min is not None:
        temp_min = round(min(temp_min, float(daily_om['temp_min'])), 1)
    if 'temp_max' in daily_om and temp_max is not None:
        temp_max = round(max(temp_max, float(daily_om['temp_max'])), 1)

    # Temperatura representativa do dia (preferência por 12h–15h, senão média)
    daytime = [s['temp_c'] for s in slots if 11 <= s['hour'] <= 16 and s.get('temp_c') is not None]
    if daytime:
        rep_temp = round(sum(daytime) / len(daytime), 1)
    elif temps:
        rep_temp = round(sum(temps) / len(temps), 1)
    elif temp_min is not None and temp_max is not None:
        rep_temp = round((temp_min + temp_max) / 2.0, 1)
    else:
        rep_temp = None

    rain_info = _extract_rain_schedule(slots, min_hour=min_hour_for_rain)
    rain_prob = rain_info['max_prob']
    if 'rain_prob' in daily_om and (min_hour_for_rain == 0 or rain_prob is None):
        om_p = int(round(float(daily_om['rain_prob'])))
        rain_prob = om_p if rain_prob is None else max(rain_prob, om_p)

    rain_mm = rain_info['total_mm']
    if 'rain_mm' in daily_om and min_hour_for_rain == 0:
        rain_mm = round(max(rain_mm, float(daily_om['rain_mm'])), 1)

    symbols = [s['symbol'] for s in slots if s.get('symbol')]
    if symbols:
        dominant_sym = max(symbols, key=_symbol_severity)
    elif 'weather_code' in daily_om:
        dominant_sym = _WMO_TO_MET_SYMBOL.get(int(daily_om['weather_code']), '')
    else:
        dominant_sym = ''

    avg_hum = round(sum(hums) / len(hums), 1) if hums else None
    max_wind = round(max(winds), 1) if winds else None
    feels = _compute_feels_like_c(rep_temp, avg_hum, max_wind)

    return {
        'date': target_iso,
        'temp_c': rep_temp,
        'temp_min': temp_min,
        'temp_max': temp_max,
        'feels_like_c': feels,
        'humidity': avg_hum,
        'wind_kmh': max_wind,
        'rain_prob': rain_prob,
        'rain_mm': rain_mm,
        'symbol_code': dominant_sym,
        'rain_info': rain_info,
    }


def forecast_for_config(location, state, callback, day: str = ''):
    global _client, _identity
    try:
        import elo_config
        cfg = elo_config.get_config()
        loc = cfg['location']
        if not isinstance(location, str) or not isinstance(state, str):
            return 'Erro: Informe cidade e estado válidos.'
        aliases = {'', 'aqui', 'minha cidade', 'nossa cidade', 'estudio', 'studio',
                   'minha regiao', 'nossa regiao', 'tempo', 'clima', 'temperatura',
                   'hoje', 'agora', 'atual', 'previsao', 'previsão', 'local', 'cidade'}
        req_city, req_state = _split_location_and_state(location, state)
        requested = _normalized(req_city)
        is_generic_local_alias = requested in aliases
        norm_city = _normalized(loc['city']) if loc.get('city') else ''
        cfg_state = loc.get('state', '') or ''
        state_conflicts_with_config = bool(
            req_state.strip()
            and not _state_matches(req_state, cfg_state)
            and not _state_matches(req_state, loc.get('country', '') or '')
        )
        matches_configured_city = (
            not state_conflicts_with_config
            and (
                is_generic_local_alias
                or (norm_city and (requested == norm_city or norm_city in requested or requested.startswith(norm_city)))
            )
        )

        identity = cfg.get('weather_user_agent') or 'EloCommercial/2.0 (Jones Moraes; https://github.com/JonesMoraes/ultron-neural)'
        with _lock:
            if _client is None or _identity != identity:
                _client = WeatherClient(identity)
                _identity = identity
            client = _client

        if is_generic_local_alias and not loc.get('confirmed'):
            return 'Erro: Confirme cidade, país e coordenadas nas configurações de clima.'

        if matches_configured_city and loc.get('confirmed'):
            lat = loc['latitude']
            lon = loc['longitude']
            display_city = loc['city']
            display_state = loc['state']
            display_country = loc['country']
        else:
            # Dynamic geocoding for any explicitly spoken/requested city (even if Settings isn't confirmed yet)
            geo = geocode_location(req_city, req_state)
            if not geo:
                return f'Erro: Não foi possível localizar a cidade "{location}". Verifique a grafia e tente novamente.'
            lat, lon, display_city, display_state, display_country = geo

        now_dt = _local_now()
        local_tz = now_dt.tzinfo
        today_iso = now_dt.date().isoformat()
        target_plan = resolve_target_days(day, now_dt=now_dt)
        target_mode = target_plan['mode']
        target_dates = target_plan['dates']
        target_label = target_plan['label']
        display = ', '.join(part for part in (display_city, display_state, display_country) if part)

        # Consulta paralela: Fonte 1 (MET Norway + Open-Meteo) e Fonte 2 (Google Weather via Gemini Search)
        open_meteo_data = None
        google_weather_note = None
        with ThreadPoolExecutor(max_workers=2) as pool:
            fut_om = pool.submit(_fetch_open_meteo_forecast, lat, lon)
            fut_google = pool.submit(_fetch_google_weather_via_gemini, display, target_label, target_dates)
            forecast = dict(client.get(lat, lon))
            try:
                open_meteo_data = fut_om.result(timeout=4.2)
            except Exception:
                open_meteo_data = None
            try:
                google_weather_note = fut_google.result(timeout=6.5)
            except Exception:
                google_weather_note = None

        met_timeseries: list[dict] = []
        try:
            url = met_weather.forecast_url(lat, lon)
            entry = getattr(client, '_cache', {}).get(url)
            if entry and 'raw' in entry:
                met_timeseries = entry['raw'].get('properties', {}).get('timeseries', []) or []
        except Exception:
            met_timeseries = []

        if forecast.get('feels_like_c') is None:
            computed_feels = _compute_feels_like_c(
                forecast.get('temp_c'),
                forecast.get('humidity'),
                forecast.get('wind_kmh'),
            )
            if computed_feels is not None:
                forecast['feels_like_c'] = computed_feels

        # Calcula resumo detalhado do dia alvo e dos próximos dias
        primary_date = target_dates[0]
        primary_day_summary = _summarize_day_from_sources(
            primary_date,
            met_timeseries,
            open_meteo_data,
            local_tz,
            min_hour_for_rain=(now_dt.hour if primary_date == today_iso else 0),
        )

        # Para 'hoje', também calcula min/max nas próximas 24h via MET caso ainda faltem
        if target_mode == 'today':
            if primary_day_summary:
                if primary_day_summary.get('temp_min') is not None:
                    forecast['temp_min'] = primary_day_summary['temp_min']
                if primary_day_summary.get('temp_max') is not None:
                    forecast['temp_max'] = primary_day_summary['temp_max']
                if primary_day_summary.get('rain_prob') is not None:
                    forecast['rain_prob'] = primary_day_summary['rain_prob']
            if forecast.get('temp_min') is None or forecast.get('temp_max') is None:
                try:
                    now_ts = time.time()
                    day_temps = []
                    for item in met_timeseries:
                        t_str = item.get('time')
                        if t_str:
                            ts = met_weather._timestamp(t_str)
                            if now_ts - 3600 <= ts <= now_ts + 86400:
                                val = item.get('data', {}).get('instant', {}).get('details', {}).get('air_temperature')
                                if isinstance(val, (int, float)):
                                    day_temps.append(val)
                    if day_temps:
                        forecast['temp_min'] = round(min(day_temps), 1)
                        forecast['temp_max'] = round(max(day_temps), 1)
                except Exception:
                    pass
        elif primary_day_summary:
            # Dia futuro específico (ex.: amanhã, domingo, dia 25): projeta os dados reais daquele dia
            if primary_day_summary.get('temp_c') is not None:
                forecast['temp_c'] = primary_day_summary['temp_c']
            if primary_day_summary.get('temp_min') is not None:
                forecast['temp_min'] = primary_day_summary['temp_min']
            if primary_day_summary.get('temp_max') is not None:
                forecast['temp_max'] = primary_day_summary['temp_max']
            if primary_day_summary.get('feels_like_c') is not None:
                forecast['feels_like_c'] = primary_day_summary['feels_like_c']
            if primary_day_summary.get('humidity') is not None:
                forecast['humidity'] = primary_day_summary['humidity']
            if primary_day_summary.get('wind_kmh') is not None:
                forecast['wind_kmh'] = primary_day_summary['wind_kmh']
            if primary_day_summary.get('rain_prob') is not None:
                forecast['rain_prob'] = primary_day_summary['rain_prob']
            if primary_day_summary.get('rain_mm') is not None:
                forecast['rain_mm'] = primary_day_summary['rain_mm']
            if primary_day_summary.get('symbol_code'):
                forecast['symbol_code'] = primary_day_summary['symbol_code']
            forecast['forecast_at'] = f"{primary_date} ({target_label})"

        # Prévia dos próximos dias (para multi-dia ou continuidade natural)
        outlook_dates = target_dates if target_mode == 'multi_day' else [
            (now_dt.date() + timedelta(days=offset)).isoformat() for offset in (1, 2, 3)
        ]
        outlook_summaries = []
        for d_iso in outlook_dates:
            if d_iso == primary_date and target_mode == 'single_day':
                continue
            s_day = _summarize_day_from_sources(d_iso, met_timeseries, open_meteo_data, local_tz, min_hour_for_rain=0)
            if s_day:
                outlook_summaries.append(s_day)
    except Exception:
        return 'Erro: Não foi possível obter uma previsão válida. Confira a configuração ou tente mais tarde.'

    symbol = forecast.get('symbol_code') or ''
    is_day = True if symbol.endswith('_day') else False if symbol.endswith('_night') else (True if target_mode != 'today' else None)
    temp_emoji = _temperature_emoji(forecast.get('temp_c'))
    condition, icon, cond_emoji = _describe_symbol(symbol, temp_emoji, is_day)

    payload = dict(forecast, type='weather_hud', location=display,
                   condition_text=condition, condition_emoji=cond_emoji,
                   temp_emoji=temp_emoji, icon_type=icon, is_day=is_day,
                   indoor_temp_c=None, indoor_label='')
    projected = False
    if callback:
        try:
            callback(payload)
            projected = True
        except Exception:
            pass

    def value(key, unit):
        number = forecast.get(key)
        return 'Não informado' if number is None else f'{number:g}{unit}'

    header_suffix = '' if target_mode == 'today' else f' — {target_label}'
    lines = [
        f'Previsão meteorológica: {display}{header_suffix} {cond_emoji}',
        'Dados de modelo meteorológico, não medição local em tempo real.',
        f'Condição: {cond_emoji} {condition}',
        f'Temperatura prevista: {value("temp_c", "°C")} {temp_emoji}',
    ]
    if forecast.get('feels_like_c') is not None:
        lines.append(f'Sensação térmica estimada: {forecast["feels_like_c"]:g}°C')
    if forecast.get('temp_min') is not None and forecast.get('temp_max') is not None:
        day_tag = 'hoje' if target_mode == 'today' else target_label
        lines.append(f'Variação térmica ({day_tag}): Mínima de {forecast["temp_min"]:g}°C | Máxima de {forecast["temp_max"]:g}°C')
    lines.append(f'Umidade: {value("humidity", "%")} | Vento: {value("wind_kmh", " km/h")}')
    if forecast.get('rain_prob') is not None:
        lines.append(f'Probabilidade de chuva: {forecast["rain_prob"]}% | Precipitação prevista para o intervalo: {value("rain_mm", " mm")}')
    else:
        lines.append(f'Precipitação prevista para o intervalo: {value("rain_mm", " mm")}')

    if primary_day_summary and primary_day_summary.get('rain_info'):
        lines.append(f'Horário/janela de chuva ({target_label}): {primary_day_summary["rain_info"]["summary"]}')

    if outlook_summaries:
        title_outlook = 'Previsão dia a dia:' if target_mode == 'multi_day' else 'Próximos dias:'
        lines.append(title_outlook)
        for s_day in outlook_summaries[:6]:
            d_lbl = _format_date_pt(s_day['date'], today_iso)
            c_txt, _, c_em = _describe_symbol(s_day.get('symbol_code', ''), '🌡️', True)
            t_min = f"{s_day['temp_min']:g}°C" if s_day.get('temp_min') is not None else '?'
            t_max = f"{s_day['temp_max']:g}°C" if s_day.get('temp_max') is not None else '?'
            r_prob = f"{s_day['rain_prob']}%" if s_day.get('rain_prob') is not None else '—'
            r_mm = f"{s_day['rain_mm']:g} mm" if s_day.get('rain_mm') is not None else '0 mm'
            r_win = ''
            r_info = s_day.get('rain_info') or {}
            if r_info.get('will_rain') and r_info.get('windows'):
                w0 = r_info['windows'][0]
                r_win = f" ({w0['start']}–{w0['end']})"
            lines.append(f"- {d_lbl}: {c_em} {c_txt}, mín {t_min} / máx {t_max}, chuva {r_prob} / {r_mm}{r_win}")

    lines.extend([
        f'Intervalo da previsão: {forecast.get("forecast_at")}',
        f'Modelo atualizado em: {forecast.get("updated_at")}',
        'Fonte: MET Norway — https://www.met.no/' + (' + Open-Meteo (probabilidade/horário de chuva)' if open_meteo_data else ''),
        'Licença: CC BY 4.0 — https://creativecommons.org/licenses/by/4.0/',
    ])
    if google_weather_note:
        lines.append(f'Fonte complementar (Google Weather via Gemini Search): {google_weather_note}')
    if forecast.get('deprecated'):
        lines.append('Aviso: o fornecedor sinalizou versão depreciada do serviço.')

    cur_t = forecast.get('temp_c')
    min_t = forecast.get('temp_min')
    max_t = forecast.get('temp_max')
    rain_vocal = ''
    if primary_day_summary and primary_day_summary.get('rain_info'):
        rain_vocal = f" {primary_day_summary['rain_info']['summary']}"
    if target_mode == 'today':
        if cur_t is not None and min_t is not None and max_t is not None:
            lines.append(f'Resumo vocal: A temperatura em {display_city} está em {cur_t:g} graus Celsius, com mínima prevista de {min_t:g} graus e máxima alcançando {max_t:g} graus hoje.{rain_vocal}')
        elif cur_t is not None:
            lines.append(f'Resumo vocal: A temperatura em {display_city} está em {cur_t:g} graus Celsius.{rain_vocal}')
    else:
        if min_t is not None and max_t is not None:
            lines.append(f'Resumo vocal: Para {target_label} em {display_city}, a previsão indica {condition.lower()}, com mínima de {min_t:g} graus e máxima de {max_t:g} graus Celsius.{rain_vocal}')
        elif cur_t is not None:
            lines.append(f'Resumo vocal: Para {target_label} em {display_city}, a temperatura prevista fica em torno de {cur_t:g} graus Celsius.{rain_vocal}')

    if projected:
        lines.append('Card meteorológico enviado à interface.')
    return '\n'.join(lines)
