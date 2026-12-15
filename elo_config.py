"""Configuração comercial; não lê perfis de outros programas."""
import asyncio
import concurrent.futures
import copy
from datetime import datetime, timezone
import json
import os
import math
import re
from pathlib import Path
import threading
import uuid
from mcp_runtime import NOTION_MCP_URL, validate_mcp_endpoint
from commercial_paths import get_data_dir
from secret_store import read_secrets, write_secrets
from elo_reasoning import public_settings, update_settings

ROOT = Path(__file__).resolve().parent
_INITIAL_CONFIG_PATH = get_data_dir() / 'config.json'
_INITIAL_SOUL_PATH = get_data_dir() / 'ELO_SOUL.md'
CONFIG_PATH = _INITIAL_CONFIG_PATH
ENV_PATH = get_data_dir() / '.env.local'  # compatibilidade: nunca escrito ou importado
SOUL_PATH = _INITIAL_SOUL_PATH
LOCK = threading.RLock()
MASK = '********'
_LAST_TEST_KEY_META = threading.local()
_KEY_STATUSES = {'untested', 'available', 'rate_limit', 'invalid'}
_EXTERNAL_KEY_PROVIDERS = ('openai', 'anthropic')
_EXTERNAL_DEFAULT_MODELS = {
    'openai': 'gpt-4.1-mini',
    'anthropic': 'claude-sonnet-4-6',
}
from gemini_models import LIVE_MODEL, TEXT_MODELS
SUPPORTED_TEXT_MODELS = TEXT_MODEL_FALLBACK_CHAIN = TEXT_MODELS
SUPPORTED_LIVE_MODELS = LIVE_MODEL_FALLBACK_CHAIN = (LIVE_MODEL,)
OFFICIAL_VOICES = json.loads((ROOT / 'voices.json').read_text(encoding='utf-8'))
OFFICIAL_VOICE_IDS = {voice['id'] for voice in OFFICIAL_VOICES}
VOICE_FIELDS = ('voice', 'jinx_voice')
APP_ICON_IDS = {
    'app_icon': {f'{number:02d}' for number in range(1, 12)},
    'jinx_app_icon': {'default', *(f'{number:02d}' for number in range(1, 11))},
}
VOICE_EFFECT_FIELDS = ('voice_effect', 'jinx_voice_effect')
DEFAULTS = {
    'app_settings': {'user_name':'Usuário', 'agent_name':'ULTRON', 'voice':'Enceladus',
                     'jinx_name':'JINX', 'jinx_voice':'Zephyr',
                     'text_model':TEXT_MODELS[0], 'live_model':'gemini-3.8-live',
                     'thinking_level':'MEDIUM', 'app_icon':'04', 'jinx_app_icon':'default',
                     'voice_effect':'0', 'jinx_voice_effect':'0'},
    'mcp_servers': [], 'allowed_paths': [],
    'location': {'city':'São Paulo', 'state':'SP', 'country':'BR',
                 'latitude':None, 'longitude':None, 'confirmed':False},
    'weather_user_agent': '',
    'permissions': {'files':True, 'internet':True, 'browser':True, 'computer':True, 'terminal':True, 'media':True},
    'action_effects': {'enabled':True, 'intensity':'medium', 'show_filename':True},
    'performance': {'mode':'auto'},
}


def _performance_update(previous, updates):
    if not isinstance(updates, dict):
        raise ValueError('Configuração de desempenho precisa ser um objeto.')
    merged = {**DEFAULTS['performance'], **(previous if isinstance(previous, dict) else {})}
    if 'mode' in updates:
        mode = str(updates['mode'] or '').strip().lower()
        if mode not in ('auto', 'lite', 'balanced', 'high'):
            raise ValueError('Modo de desempenho deve ser auto, lite, balanced ou high.')
        merged['mode'] = mode
    return merged


def _action_effects_update(previous, updates):
    if not isinstance(updates, dict):
        raise ValueError('Preferências de efeitos devem ser um objeto.')
    merged = {**DEFAULTS['action_effects'], **(previous if isinstance(previous, dict) else {})}
    if 'enabled' in updates:
        if not isinstance(updates['enabled'], bool):
            raise ValueError('Ativação de efeitos deve ser verdadeiro/falso.')
        merged['enabled'] = updates['enabled']
    if 'show_filename' in updates:
        if not isinstance(updates['show_filename'], bool):
            raise ValueError('Exibir nome do arquivo deve ser verdadeiro/falso.')
        merged['show_filename'] = updates['show_filename']
    if 'intensity' in updates:
        level = str(updates['intensity'] or '').strip().lower()
        if level not in ('low', 'medium', 'high'):
            raise ValueError('Intensidade de efeitos deve ser low, medium ou high.')
        merged['intensity'] = level
    return merged


def _location_update(previous, updates):
    """Explicit coordinates only; a changed city must not inherit another city's pin."""
    if not isinstance(updates, dict):
        raise ValueError('Localização precisa ser um objeto.')
    location = {**DEFAULTS['location'], **previous}
    changed = False
    for name in ('city', 'state', 'country'):
        if name in updates:
            text = updates[name]
            if not isinstance(text, str) or len(text) > 100 or any(ord(c) < 32 for c in text):
                raise ValueError('Cidade/estado/país inválidos.')
            text = text.strip()
            if name == 'country':
                text = text.upper()
                if len(text) != 2 or not text.isascii() or not text.isalpha():
                    raise ValueError('País deve usar código de duas letras.')
            if name == 'city' and not text:
                raise ValueError('Informe a cidade.')
            changed |= text != location[name]
            location[name] = text
    if changed:
        location.update(latitude=None, longitude=None, confirmed=False)
    for name in ('latitude', 'longitude', 'confirmed'):
        if name in updates:
            location[name] = updates[name]
    if not isinstance(location['confirmed'], bool):
        raise ValueError('Confirmação de localização deve ser verdadeiro/falso.')
    lat, lon = location['latitude'], location['longitude']
    if lat is not None or lon is not None:
        for value, limit in ((lat, 90), (lon, 180)):
            if (isinstance(value, bool) or not isinstance(value, (int, float))
                    or not math.isfinite(value) or not -limit <= value <= limit):
                raise ValueError('Coordenadas inválidas; informe latitude e longitude.')
    if location['confirmed'] and (lat is None or lon is None):
        raise ValueError('Confirme somente após informar coordenadas da cidade.')
    return location


def _weather_identity(value):
    # Public contact identification, never an API credential or the buyer's Google key.
    if (not isinstance(value, str) or len(value) > 300
            or any(ord(c) < 32 for c in value)
            or (value and not ('https://' in value or '@' in value))):
        raise ValueError('Informe identificação pública e contato do aplicativo para clima.')
    return value.strip()

def _config_path() -> Path:
    if CONFIG_PATH != _INITIAL_CONFIG_PATH:
        return Path(CONFIG_PATH)
    return get_data_dir() / 'config.json'

def _read_config_json():
    cfg_path = _config_path()
    if not cfg_path.exists():
        return copy.deepcopy(DEFAULTS)
    try:
        cfg = json.loads(cfg_path.read_text(encoding='utf-8'))
        if not isinstance(cfg, dict):
            raise ValueError()
        result = copy.deepcopy(DEFAULTS)
        result.update(cfg)
        saved_settings = dict(cfg.get('app_settings', {}))
        app_settings = {**DEFAULTS['app_settings'], **saved_settings}
        for field, previous_name in (('agent_name', 'elo'), ('jinx_name', 'jinx')):
            if str(app_settings[field]).strip().casefold() == previous_name:
                app_settings[field] = DEFAULTS['app_settings'][field]
        app_settings['live_model'] = LIVE_MODEL
        if app_settings.get('text_model') not in TEXT_MODELS:
            app_settings['text_model'] = TEXT_MODELS[0]
        for field, allowed_icons in APP_ICON_IDS.items():
            icon = app_settings[field]
            if not isinstance(icon, str) or icon not in allowed_icons:
                app_settings[field] = DEFAULTS['app_settings'][field]
        for field in VOICE_FIELDS:
            if app_settings.get(field) not in OFFICIAL_VOICE_IDS:
                app_settings[field] = DEFAULTS['app_settings'][field]
        for field in VOICE_EFFECT_FIELDS:
            value = str(app_settings[field])
            app_settings[field] = value if value in {str(level) for level in range(101)} else '0'
        result['app_settings'] = app_settings
        result['permissions'] = {**DEFAULTS['permissions'], **cfg.get('permissions', {})}
        raw_effects = cfg.get('action_effects', {})
        eff_level = str(raw_effects.get('intensity', 'medium')).strip().lower() if isinstance(raw_effects, dict) else 'medium'
        if eff_level not in ('low', 'medium', 'high'):
            eff_level = 'medium'
        result['action_effects'] = {
            'enabled': bool(raw_effects.get('enabled', True)) if isinstance(raw_effects, dict) else True,
            'intensity': eff_level,
            'show_filename': bool(raw_effects.get('show_filename', True)) if isinstance(raw_effects, dict) else True,
        }
        raw_perf = cfg.get('performance', {})
        perf_mode = str(raw_perf.get('mode', 'auto')).strip().lower() if isinstance(raw_perf, dict) else 'auto'
        if perf_mode not in ('auto', 'lite', 'balanced', 'high'):
            perf_mode = 'auto'
        result['performance'] = {'mode': perf_mode}
        return result
    except (ValueError, TypeError):
        raise ValueError('Configuração local inválida; restaure seu backup de configuração.') from None

def _write_config_json(cfg):
    cfg_path = _config_path()
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = cfg_path.with_suffix('.tmp')
    temporary.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding='utf-8')
    os.replace(temporary, cfg_path)

def _soul_path(persona):
    base = Path(SOUL_PATH) if SOUL_PATH != _INITIAL_SOUL_PATH else (get_data_dir() / 'ELO_SOUL.md')
    return base if persona == 'elo' else base.with_name('JINX_SOUL.md')

def get_soul(persona='elo'):
    path = _soul_path(persona)
    if path.exists():
        return path.read_text(encoding='utf-8')
    return (ROOT / ('JINX_SOUL.md' if persona == 'jinx' else 'ULTRON_SOUL.md')).read_text(encoding='utf-8')

def mask_api_key(key: str) -> str:
    raw = str(key or '').strip()
    if not raw:
        return ''
    if len(raw) >= 10:
        return f'{raw[:4]}••••{raw[-4:]}'
    if len(raw) >= 4:
        return f'{raw[:2]}••••{raw[-2:]}'
    return '••••'


def _is_usable_raw_key(key) -> bool:
    if not isinstance(key, str):
        return False
    stripped = key.strip()
    return bool(
        stripped
        and stripped != MASK
        and '...' not in stripped
        and '••••' not in stripped
        and not any(ord(c) < 32 for c in stripped)
    )


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace('+00:00', 'Z')


def _refresh_env_api_keys(key_value: str) -> None:
    clean = str(key_value or '').strip()
    for env_name in ('ELO_GOOGLE_API_KEY', 'GEMINI_API_KEY', 'GOOGLE_API_KEY'):
        if clean:
            os.environ[env_name] = clean
        else:
            os.environ.pop(env_name, None)


def _sync_key_bank_locked(secret: dict) -> tuple[list[dict], str | None]:
    raw_entries = secret.get('api_keys')
    normalized: list[dict] = []
    seen_keys: set[str] = set()
    seen_ids: set[str] = set()

    if isinstance(raw_entries, list):
        for idx, item in enumerate(raw_entries):
            if not isinstance(item, dict):
                continue
            raw_key = str(item.get('key') or '').strip()
            if not _is_usable_raw_key(raw_key) or raw_key in seen_keys:
                continue
            seen_keys.add(raw_key)
            key_id = str(item.get('id') or '').strip() or f'key-{idx + 1}'
            while key_id in seen_ids:
                key_id = f'key-{uuid.uuid4().hex[:8]}'
            seen_ids.add(key_id)
            label = str(item.get('label') or '').strip()[:80] or f'Chave {len(normalized) + 1}'
            status = str(item.get('status') or 'untested').strip()
            if status not in _KEY_STATUSES:
                status = 'untested'
            checked_at = str(item.get('last_checked_at') or '').strip()
            normalized.append({
                'id': key_id,
                'label': label,
                'key': raw_key,
                'status': status,
                'last_checked_at': checked_at,
            })

    legacy_key = str(secret.get('google_key') or '').strip()
    active_id = str(secret.get('active_key_id') or '').strip() or None
    if _is_usable_raw_key(legacy_key) and legacy_key not in seen_keys:
        new_id = 'key-1' if 'key-1' not in seen_ids else f'key-{uuid.uuid4().hex[:8]}'
        normalized.insert(0, {
            'id': new_id,
            'label': 'Chave Principal' if not normalized else f'Chave {len(normalized) + 1}',
            'key': legacy_key,
            'status': 'untested',
            'last_checked_at': '',
        })
        active_id = new_id

    if normalized:
        if not any(entry['id'] == active_id for entry in normalized):
            active_id = normalized[0]['id']
        active_entry = next(entry for entry in normalized if entry['id'] == active_id)
        secret['api_keys'] = normalized
        secret['active_key_id'] = active_id
        secret['google_key'] = active_entry['key']
    else:
        active_id = None
        secret['api_keys'] = []
        secret.pop('active_key_id', None)
        secret.pop('google_key', None)

    return normalized, active_id


def _public_api_key_bank(secret: dict) -> dict:
    entries, active_id = _sync_key_bank_locked(secret)
    keys_public = [
        {
            'id': entry['id'],
            'label': entry['label'],
            'masked': mask_api_key(entry['key']),
            'active': entry['id'] == active_id,
            'status': entry['status'],
            'last_checked_at': entry.get('last_checked_at', ''),
        }
        for entry in entries
    ]
    available = sum(1 for entry in entries if entry.get('status') in ('available', 'untested'))
    return {
        'total': len(entries),
        'available': available,
        'active_id': active_id,
        'keys': keys_public,
    }


def _sync_external_provider_key_bank_locked(secret: dict, provider: str) -> tuple[list[dict], str | None]:
    """Normalize one non-Gemini key bank stored inside the encrypted secret vault."""
    provider_banks = secret.get('provider_api_keys')
    if not isinstance(provider_banks, dict):
        provider_banks = {}
        secret['provider_api_keys'] = provider_banks
    bank = provider_banks.get(provider)
    if not isinstance(bank, dict):
        bank = {}
        provider_banks[provider] = bank

    entries: list[dict] = []
    seen_keys: set[str] = set()
    seen_ids: set[str] = set()
    raw_entries = bank.get('keys')
    if isinstance(raw_entries, list):
        for index, item in enumerate(raw_entries):
            if not isinstance(item, dict):
                continue
            key = item.get('key')
            if not isinstance(key, str):
                continue
            key = key.strip()
            if (not _is_usable_raw_key(key) or len(key) > 1000
                    or any(ord(char) <= 32 or ord(char) > 126 for char in key)
                    or key in seen_keys):
                continue
            seen_keys.add(key)
            key_id = str(item.get('id') or '').strip() or f'{provider}-{index + 1}'
            while key_id in seen_ids:
                key_id = f'{provider}-{uuid.uuid4().hex[:8]}'
            seen_ids.add(key_id)
            label = item.get('label')
            if not isinstance(label, str) or any(ord(char) < 32 for char in label):
                label = ''
            label = label.strip()[:80] or f'{provider.title()} {len(entries) + 1}'
            status = item.get('status')
            if status not in _KEY_STATUSES:
                status = 'untested'
            checked_at = item.get('last_checked_at')
            if not isinstance(checked_at, str):
                checked_at = ''
            entries.append({
                'id': key_id,
                'label': label,
                'key': key,
                'status': status,
                'last_checked_at': checked_at.strip()[:64],
            })

    active_id = str(bank.get('active_id') or '').strip() or None
    if not any(entry['id'] == active_id for entry in entries):
        active_id = entries[0]['id'] if entries else None
    bank['keys'] = entries
    if active_id:
        bank['active_id'] = active_id
    else:
        bank.pop('active_id', None)
    return entries, active_id


def _public_provider_key_bank(entries: list[dict], active_id: str | None) -> dict:
    public_entries = [{
        'id': entry['id'],
        'label': entry['label'],
        'masked': mask_api_key(entry['key']),
        'active': entry['id'] == active_id,
        'status': entry['status'],
        'last_checked_at': entry.get('last_checked_at', ''),
    } for entry in entries]
    return {
        'total': len(public_entries),
        'available': sum(1 for entry in entries if entry['status'] in ('available', 'untested')),
        'active_id': active_id,
        'keys': public_entries,
    }


def _migrate_legacy_provider_keys_locked(secret: dict) -> bool:
    """Move legacy per-provider `reasoning.<provider>.key` values into key banks."""
    reasoning = secret.get('reasoning')
    if not isinstance(reasoning, dict):
        return False
    changed = False
    for provider in _EXTERNAL_KEY_PROVIDERS:
        settings = reasoning.get(provider)
        if not isinstance(settings, dict) or 'key' not in settings:
            continue
        legacy_key = settings.pop('key')
        if isinstance(legacy_key, str) and _is_usable_raw_key(legacy_key.strip()):
            legacy_key = legacy_key.strip()
            entries, active_id = _sync_external_provider_key_bank_locked(secret, provider)
            if not any(entry['key'] == legacy_key for entry in entries):
                new_id = f'{provider}-{uuid.uuid4().hex[:8]}'
                entries.append({
                    'id': new_id,
                    'label': f'{provider.title()} Principal',
                    'key': legacy_key,
                    'status': 'untested',
                    'last_checked_at': '',
                })
                bank = secret['provider_api_keys'][provider]
                bank['keys'] = entries
                if not active_id:
                    bank['active_id'] = new_id
            elif not active_id:
                secret['provider_api_keys'][provider]['active_id'] = next(
                    entry['id'] for entry in entries if entry['key'] == legacy_key
                )
        changed = True
    return changed


def import_provider_api_keys(payload: dict) -> dict:
    """Validate and atomically import provider keys into the encrypted vault."""
    if not isinstance(payload, dict):
        raise ValueError('O JSON precisa ser um objeto de provedores.')
    raw_providers = payload.get('providers', payload)
    if not isinstance(raw_providers, dict) or not raw_providers:
        raise ValueError('O JSON precisa listar os provedores na raiz ou em "providers".')
    aliases = {'google_gemini': 'gemini', 'google-gemini': 'gemini'}
    normalized_providers: dict[str, list] = {}
    for raw_name, entries in raw_providers.items():
        if not isinstance(raw_name, str):
            raise ValueError('Nome de provedor inválido.')
        provider = aliases.get(raw_name.strip().lower(), raw_name.strip().lower())
        if re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,63}', provider) is None:
            raise ValueError('Nome de provedor inválido.')
        if provider in normalized_providers:
            raise ValueError('O JSON repete um provedor por meio de nomes equivalentes.')
        normalized_providers[provider] = entries
    if len(normalized_providers) > 32:
        raise ValueError('O JSON não pode conter mais de 32 provedores.')

    prepared: dict[str, list[dict[str, str]]] = {}
    for provider, raw_entries in normalized_providers.items():
        if not isinstance(raw_entries, list):
            raise ValueError('Cada provedor deve conter uma lista de chaves.')
        parsed: list[dict[str, str]] = []
        for item in raw_entries:
            if isinstance(item, str):
                key, label = item, ''
            elif isinstance(item, dict):
                key_value = item.get('key') if 'key' in item else item.get('api_key')
                label_value = item.get('label', '')
                if not isinstance(key_value, str) or not isinstance(label_value, str):
                    raise ValueError('Uma chave ou rótulo do JSON tem formato inválido.')
                key, label = key_value, label_value
            else:
                raise ValueError('Cada chave deve ser texto ou um objeto com key e label.')
            key = key.strip()
            label = label.strip()
            if (not _is_usable_raw_key(key) or len(key) > 1000
                    or any(ord(char) <= 32 or ord(char) > 126 for char in key)):
                raise ValueError('Uma chave do JSON tem formato inválido.')
            if len(label) > 80 or any(ord(char) < 32 for char in label):
                raise ValueError('Um rótulo do JSON tem formato inválido.')
            parsed.append({'key': key, 'label': label})
        prepared[provider] = parsed

    if not any(prepared.values()):
        raise ValueError('O JSON não contém chaves para importar.')

    with LOCK:
        try:
            secret = copy.deepcopy(read_secrets())
        except RuntimeError:
            raise ValueError('Não foi possível abrir o cofre local; nenhuma chave foi importada.') from None
        if not isinstance(secret, dict):
            raise ValueError('O cofre local tem formato inválido; nenhuma chave foi importada.')
        _migrate_legacy_provider_keys_locked(secret)

        current: dict[str, tuple[list[dict], str | None]] = {}
        for provider in prepared:
            if provider == 'gemini':
                entries, active_id = _sync_key_bank_locked(secret)
            else:
                entries, active_id = _sync_external_provider_key_bank_locked(secret, provider)
            current[provider] = (entries, active_id)

        additions: dict[str, list[dict[str, str]]] = {}
        duplicates = 0
        for provider, incoming in prepared.items():
            existing_entries = current[provider][0]
            existing_keys = {entry['key'] for entry in existing_entries}
            additions[provider] = []
            for item in incoming:
                if item['key'] in existing_keys:
                    duplicates += 1
                    continue
                existing_keys.add(item['key'])
                additions[provider].append(item)
            if len(existing_entries) + len(additions[provider]) > 50:
                raise ValueError(f'O banco de chaves {provider.title()} não pode ultrapassar 50 itens.')

        added = 0
        for provider, incoming in additions.items():
            entries, active_id = current[provider]
            for item in incoming:
                new_id = f'{provider}-{uuid.uuid4().hex[:8]}'
                entry = {
                    'id': new_id,
                    'label': item['label'] or f'{provider.title()} {len(entries) + 1}',
                    'key': item['key'],
                    'status': 'untested',
                    'last_checked_at': '',
                }
                entries.append(entry)
                if not active_id:
                    active_id = new_id
                added += 1
            if provider == 'gemini':
                secret['api_keys'] = entries
                if active_id:
                    secret['active_key_id'] = active_id
                    secret['google_key'] = next(entry['key'] for entry in entries if entry['id'] == active_id)
                else:
                    secret.pop('active_key_id', None)
                    secret.pop('google_key', None)
            else:
                secret.setdefault('provider_api_keys', {})[provider] = {
                    'keys': entries,
                    **({'active_id': active_id} if active_id else {}),
                }

        write_secrets(secret)
        _refresh_env_api_keys(secret.get('google_key', ''))
        return {'added': added, 'duplicates': duplicates, 'config': get_config()}


def _activation_target(entries: list[dict], active_id: str | None, key_id: str, repair_from: str | None) -> dict:
    target = next((entry for entry in entries if entry['id'] == key_id), None)
    if not target:
        raise ValueError('Chave não encontrada no banco.')
    if repair_from is not None:
        active = next((entry for entry in entries if entry['id'] == active_id), None)
        if active is None or active_id != repair_from or active['status'] not in ('invalid', 'rate_limit'):
            raise ValueError('A chave ativa mudou ou voltou a responder. Teste novamente.')
        if target['status'] != 'available':
            raise ValueError('A chave reserva precisa passar no teste antes da ativação.')
    return target


def activate_provider_api_key(provider: str, key_id: str, *, repair_from: str | None = None) -> dict:
    if not isinstance(provider, str) or provider == 'gemini' or re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,63}', provider) is None:
        raise ValueError('Provedor inválido.')
    with LOCK:
        secret = read_secrets()
        entries, active_id = _sync_external_provider_key_bank_locked(secret, provider)
        _activation_target(entries, active_id, key_id, repair_from)
        secret['provider_api_keys'][provider]['active_id'] = key_id
        write_secrets(secret)
        return get_config()


def remove_provider_api_key(provider: str, key_id: str) -> dict:
    if not isinstance(provider, str) or provider == 'gemini' or re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,63}', provider) is None:
        raise ValueError('Provedor inválido.')
    with LOCK:
        secret = read_secrets()
        entries, active_id = _sync_external_provider_key_bank_locked(secret, provider)
        kept = [entry for entry in entries if entry['id'] != key_id]
        if len(kept) == len(entries):
            raise ValueError('Chave não encontrada no banco.')
        bank = secret['provider_api_keys'][provider]
        bank['keys'] = kept
        if active_id == key_id:
            if kept:
                bank['active_id'] = kept[0]['id']
            else:
                bank.pop('active_id', None)
        write_secrets(secret)
        return get_config()


def get_provider_api_key(provider: str, key_id: str | None = None) -> str:
    if not isinstance(provider, str) or provider == 'gemini' or re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,63}', provider) is None:
        return ''
    with LOCK:
        try:
            secret = read_secrets()
        except RuntimeError:
            return ''
        entries, active_id = _sync_external_provider_key_bank_locked(secret, provider)
        target = key_id or active_id
        entry = next((item for item in entries if item['id'] == target), None)
        return entry['key'] if entry else ''


def set_provider_api_key_status(provider: str, key_id: str, status: str) -> dict:
    if not isinstance(provider, str) or provider == 'gemini' or re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,63}', provider) is None or status not in _KEY_STATUSES:
        raise ValueError('Provedor ou estado da chave inválido.')
    with LOCK:
        secret = read_secrets()
        entries, _ = _sync_external_provider_key_bank_locked(secret, provider)
        entry = next((item for item in entries if item['id'] == key_id), None)
        if not entry:
            raise ValueError('Chave não encontrada no banco.')
        entry['status'] = status
        entry['last_checked_at'] = datetime.now(timezone.utc).isoformat()
        write_secrets(secret)
        return get_config()


def _read_env_local():
    try:
        secret = read_secrets()
    except RuntimeError:
        secret = {}
    _sync_key_bank_locked(secret)
    key = secret.get('google_key', '')
    meta = _read_config_json()['app_settings']
    return {'GEMINI_API_KEY':key, 'ELO_GOOGLE_API_KEY':key, 'GOOGLE_API_KEY':key,
            'GOOGLE_GENAI_API_VERSION':'v1beta',
            'ELO_LIVE_VOICE':meta['voice'], 'ELO_GEMINI_VOICE':meta['voice'],
            'ELO_GEMINI_MODEL':meta['live_model'], 'ELO_GEMINI_TEXT_MODEL':meta['text_model'],
            'ELO_THINKING_LEVEL':meta.get('thinking_level', 'MEDIUM')}

def _refresh_browser_agent_path(servers):
    """Aponta o Browser Agent salvo para o mcp-server.mjs atual quando o caminho antigo não existe mais."""
    current = ROOT / 'tools' / 'browser-agent' / 'mcp-server.mjs'
    if not current.is_file():
        return servers
    for server in servers:
        if not isinstance(server, dict) or server.get('id') != 'browser-agent-chrome':
            continue
        args = server.get('args') or []
        if args and Path(str(args[0])).is_file():
            continue
        server['args'] = [str(current.resolve())]
    return servers

def _hydrate_remote_mcp_servers(servers):
    """Restore catalog endpoint metadata for remote MCPs saved by older ULTRON builds."""
    if not isinstance(servers, list):
        return servers
    _refresh_browser_agent_path(servers)
    try:
        import mcp_presets
        remote = {entry['id']: entry for entry in mcp_presets._catalog()
                  if entry.get('runtime') == 'http'}
    except Exception:
        return servers
    for server in servers:
        if not isinstance(server, dict):
            continue
        preset = remote.get(server.get('id'))
        if preset and not str(server.get('url') or '').strip():
            server['url'] = preset.get('url', '')
            server['auth_header_env'] = preset.get('auth_header_env', '')
    return servers

def get_runtime_mcp_servers():
    with LOCK:
        cfg = _read_config_json()
        servers = copy.deepcopy(cfg.get('mcp_servers', []))
        _hydrate_remote_mcp_servers(servers)
        try:
            values = read_secrets().get('mcp_env', {})
        except RuntimeError:
            values = {}
        for server in servers:
            server['env'] = values.get(server['id'], {})
        return servers

def get_config(mask_secrets=True):
    with LOCK:
        cfg = _read_config_json()
        meta = cfg['app_settings']
        try:
            secret = read_secrets()
        except RuntimeError:
            secret = {}
        if _migrate_legacy_provider_keys_locked(secret):
            write_secrets(secret)
        bank = _public_api_key_bank(secret)
        provider_key_banks = {}
        for provider in sorted(secret.get('provider_api_keys', {})):
            if not isinstance(provider, str) or re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,63}', provider) is None:
                continue
            entries, active_id = _sync_external_provider_key_bank_locked(secret, provider)
            provider_key_banks[provider] = _public_provider_key_bank(entries, active_id)
        has_key = bool(secret.get('google_key'))
        reasoning = public_settings(secret.get('reasoning', {}))
        for provider in _EXTERNAL_KEY_PROVIDERS:
            entries, active_id = _sync_external_provider_key_bank_locked(secret, provider)
            provider_settings = reasoning.setdefault(provider, {
                'model': _EXTERNAL_DEFAULT_MODELS[provider],
                'has_key': False,
            })
            provider_settings['has_key'] = bool(entries)
            provider_settings['key_bank'] = _public_provider_key_bank(entries, active_id)
        servers = copy.deepcopy(cfg.get('mcp_servers', []))
        _hydrate_remote_mcp_servers(servers)
        for server in servers:
            server['env'] = {name:MASK for name in secret.get('mcp_env', {}).get(server['id'], {})}
        return {**meta, 'app_settings': copy.deepcopy(meta), 'has_api_key':has_key,
                'api_key_masked':MASK if has_key else '',
                'api_key_bank': bank,
                'provider_api_key_banks': provider_key_banks,
                'reasoning': reasoning,
                'available_voices':OFFICIAL_VOICES,
                'location':_location_update(DEFAULTS['location'], cfg.get('location', {})),
                'weather_user_agent':cfg.get('weather_user_agent', ''),
                'mcp_servers':servers, 'soul':get_soul('elo'), 'jinx_soul':get_soul('jinx'),
                'permissions':cfg['permissions'], 'allowed_paths':cfg.get('allowed_paths', []),
                'action_effects':cfg.get('action_effects', copy.deepcopy(DEFAULTS['action_effects'])),
                'performance':cfg.get('performance', copy.deepcopy(DEFAULTS['performance']))}

def save_config(updates, *, _verified_launcher=None):
    if not isinstance(updates, dict):
        raise ValueError('Configuração precisa ser um objeto.')
    with LOCK:
        cfg = _read_config_json()
        try:
            secret = read_secrets()
        except RuntimeError:
            secret = {}
        entries, active_id = _sync_key_bank_locked(secret)
        nested_app = updates.get('app_settings') if isinstance(updates.get('app_settings'), dict) else {}
        for name in DEFAULTS['app_settings']:
            raw_val = updates.get(name) if name in updates else nested_app.get(name)
            if raw_val is not None:
                value = str(raw_val).strip()
                if not value or len(value) > 200:
                    raise ValueError('Nome/modelo/voz vazio ou longo demais.')
                if name in APP_ICON_IDS and value not in APP_ICON_IDS[name]:
                    raise ValueError('Ícone do aplicativo inválido.')
                if name in VOICE_FIELDS and value not in OFFICIAL_VOICE_IDS:
                    raise ValueError('Selecione uma voz oficial do Gemini Live.')
                if name in VOICE_EFFECT_FIELDS and value not in {str(level) for level in range(101)}:
                    raise ValueError('Informe uma intensidade de efeito entre 0 e 100.')
                cfg['app_settings'][name] = value
        key = updates.get('gemini_api_key') if 'gemini_api_key' in updates else updates.get('api_key')
        key_label = str(updates.get('api_key_label') or '').strip()[:80]
        key_changed = False
        if key == '':
            if active_id:
                entries = [e for e in entries if e['id'] != active_id]
                secret['api_keys'] = entries
                secret.pop('active_key_id', None)
            secret.pop('google_key', None)
            _sync_key_bank_locked(secret)
            key_changed = True
        elif _is_usable_raw_key(key):
            clean_key = key.strip()
            existing = next((e for e in entries if e['key'] == clean_key), None)
            if existing:
                if key_label:
                    existing['label'] = key_label
                secret['active_key_id'] = existing['id']
            else:
                new_id = f'key-{uuid.uuid4().hex[:8]}'
                entries.append({
                    'id': new_id,
                    'label': key_label or ('Chave Principal' if not entries else f'Chave {len(entries) + 1}'),
                    'key': clean_key,
                    'status': 'untested',
                    'last_checked_at': '',
                })
                secret['api_keys'] = entries
                secret['active_key_id'] = new_id
            _sync_key_bank_locked(secret)
            key_changed = True
        if 'location' in updates:
            cfg['location'] = _location_update(cfg.get('location', DEFAULTS['location']), updates['location'])
        if 'weather_user_agent' in updates:
            cfg['weather_user_agent'] = _weather_identity(updates['weather_user_agent'])
        if 'permissions' in updates:
            if not isinstance(updates['permissions'], dict):
                raise ValueError('Permissões precisam ser um objeto.')
            for name in DEFAULTS['permissions']:
                if name in updates['permissions']:
                    if not isinstance(updates['permissions'][name], bool):
                        raise ValueError('Permissões devem ser verdadeiro/falso.')
                    cfg['permissions'][name] = updates['permissions'][name]
        if 'action_effects' in updates:
            cfg['action_effects'] = _action_effects_update(cfg.get('action_effects'), updates['action_effects'])
        if 'performance' in updates:
            cfg['performance'] = _performance_update(cfg.get('performance'), updates['performance'])
        if 'allowed_paths' in updates:
            paths = updates['allowed_paths']
            if not isinstance(paths, list) or any(not isinstance(p,str) or not p.strip() for p in paths):
                raise ValueError('Escolha uma lista de pastas válidas.')
            cfg['allowed_paths'] = [str(Path(p).expanduser().resolve()) for p in paths]
        if 'mcp_servers' in updates:
            servers = updates['mcp_servers']
            if not isinstance(servers, list):
                raise ValueError('MCPs devem ser uma lista.')
            cleaned, envs, ids = [], {}, set()
            previous = {s['id']: s for s in _hydrate_remote_mcp_servers(
                copy.deepcopy(cfg.get('mcp_servers', [])))}
            for i, item in enumerate(servers):
                if not isinstance(item, dict):
                    raise ValueError('Cada servidor MCP precisa ser um objeto.')
                ident = str(item.get('id') or f'mcp-{i}')
                if ident in ids or len(ident)>80:
                    raise ValueError('Identificador MCP inválido ou repetido.')
                ids.add(ident)
                args, env = item.get('args', []), item.get('env', {})
                if not isinstance(args,list) or any(not isinstance(a,str) for a in args) or not isinstance(env,dict):
                    raise ValueError('Argumentos/ambiente MCP inválidos.')
                remote_url = str(item.get('url','')).strip()
                old = previous.get(ident, {})
                old_url = str(old.get('url') or '').strip()
                command = str(item.get('command', ''))
                launcher_changed = not remote_url and (
                    command != old.get('command', '') or args != old.get('args', []))
                # Apenas o reparo interno pode preservar o cofre após testar o novo launcher.
                require_new_env = (old_url != remote_url or not old or
                                   (launcher_changed and _verified_launcher != (ident, command, args)))
                values = {}
                for name, value in env.items():
                    if not isinstance(value,str) or not isinstance(name,str):
                        raise ValueError('Variáveis MCP precisam ser texto.')
                    if value == MASK:
                        value = secret.get('mcp_env', {}).get(ident, {}).get(name, '')
                        if value and require_new_env:
                            raise ValueError('O destino MCP mudou. Informe as credenciais novamente ou remova-as.')
                    values[name] = value
                auth_header_env = str(item.get('auth_header_env','')).strip()
                if auth_header_env and not re.fullmatch(r'[A-Z_][A-Z0-9_]{0,79}', auth_header_env):
                    raise ValueError('Nome de variável de autenticação MCP inválido.')
                auth_mode = str(item.get('auth_mode') or
                                ('oauth' if ident == 'second-brain' and remote_url == NOTION_MCP_URL else '')).strip().lower()
                validate_mcp_endpoint(ident, remote_url, auth_mode, auth_header_env)
                envs[ident] = values
                cleaned.append({'id':ident, 'name':str(item.get('name',ident)),
                                'enabled':item.get('enabled') is True,
                                'command':command, 'args':args,
                                'url':remote_url,
                                'auth_header_env':auth_header_env,
                                'auth_mode':auth_mode})
            cfg['mcp_servers'] = cleaned
            secret['mcp_env'] = envs
        if 'reasoning' in updates:
            _migrate_legacy_provider_keys_locked(secret)
            secret['reasoning'] = update_settings(secret.get('reasoning', {}), updates['reasoning'])
        # Gravar só depois de validar toda a entrada.
        write_secrets(secret)
        _write_config_json(cfg)
        if key_changed:
            _refresh_env_api_keys(secret.get('google_key', ''))
        for field, persona in [('soul','elo'), ('jinx_soul','jinx')]:
            if field in updates and isinstance(updates[field],str) and updates[field].strip():
                _soul_path(persona).write_text(updates[field], encoding='utf-8')
        return get_config()

def get_bionic_mcp_servers():
    return []

def sync_bionic_mcp():
    raise ValueError('Importação automática de perfis externos não está habilitada.')

def classify_provider_error(exc: Exception, context: str = 'chat') -> tuple[str, str, str]:
    """Classifica falhas da API externa do Google em códigos e mensagens claras sem expor dados privados da exceção."""
    raw = f"{type(exc).__name__} {getattr(exc, 'code', '')} {getattr(exc, 'status_code', '')} {getattr(exc, 'status', '')} {exc}".lower()
    if any(token in raw for token in (
        'resource_exhausted', 'rate limit', 'rate_limit', 'quota',
        'spending cap', 'too many requests', '429',
    )):
        return (
            'rate_limit',
            'rate-limit',
            'Os servidores externos do Google Gemini retornaram rate limit para esta chave API (sem cota disponível no momento) — o sistema do ULTRON está funcionando normalmente. Se esta chave estiver no modo gratuito (Free Tier), ative o Pay-as-you-go (pré-pago no Google Cloud Billing / AI Studio) para ampliar os limites, troque a chave API ou aguarde algum tempo.',
        )
    if any(token in raw for token in (
        'nenhuma chave encontrada', 'chave gemini nao configurada', 'nenhuma chave google configurada',
    )):
        return (
            'missing_api_key',
            'auth',
            'Nenhuma chave API do Google configurada no ULTRON. Abra o Painel, insira sua chave API e salve.',
        )
    if any(token in raw for token in (
        'api_key_invalid', 'api key not valid', 'invalid api key', 'unauthenticated',
        'permission_denied', 'permission denied', 'api_key_service_blocked',
        '401', '403',
    )):
        return (
            'invalid_api_key',
            'auth',
            'A chave API foi recusada pelo servidor do Google Gemini (inválida ou sem permissão). O motor do ULTRON está operacional; confira ou troque a chave API no Painel.',
        )
    if any(token in raw for token in (
        'not_found', 'no longer available', 'is not found for api version',
        'is not supported for generatecontent', '404',
    )):
        return (
            'model_not_found',
            'model-not-found',
            'O modelo selecionado está indisponível no provedor Google Gemini para esta chave API (o motor do ULTRON está operacional). Tente novamente ou verifique sua chave API no Painel.',
        )
    if isinstance(exc, (UnboundLocalError, NameError, AttributeError, TypeError, KeyError, IndexError)):
        return (
            'internal_engine_error',
            'local-internal',
            'Ocorreu uma falha interna local no motor do ULTRON durante esta operação (não é instabilidade da API externa do Google). O erro foi registrado no log para correção técnica.',
        )
    for kind, label in (
        (TimeoutError, 'timeout'),
        (ConnectionError, 'connection'),
        (OSError, 'io'),
        (ValueError, 'invalid-data'),
    ):
        if isinstance(exc, kind):
            if label in ('timeout', 'connection'):
                return (
                    'connection_error',
                    label,
                    'Falha de conexão com os servidores externos do Google Gemini (o sistema local do ULTRON está operacional). Verifique sua internet ou a disponibilidade do Google e tente novamente.',
                )
            return (
                'operation_failed',
                label,
                'A API externa do Google não conseguiu iniciar ou continuar a conversa Live (o sistema local do ULTRON está funcionando normalmente). Confira a chave API no Painel e tente novamente.'
                if context == 'live'
                else 'Não foi possível concluir a chamada ao provedor Google (o sistema local do ULTRON está operacional). Confira a configuração e tente novamente.',
            )
    if any(token in raw for token in (
        'timeout', 'timed out', 'time-out', 'readtimeout', 'connecttimeout', 'pooltimeout', 'writetimeout', 'deadline_exceeded',
    )):
        return (
            'connection_error',
            'timeout',
            'Falha de conexão (tempo esgotado) com os servidores externos do Google Gemini (o sistema local do ULTRON está operacional). Verifique sua internet e tente novamente.',
        )
    if any(token in raw for token in (
        'connecterror', 'networkerror', 'remoteprotocolerror', 'connection reset', 'connection aborted',
        'name or service not known', 'getaddrinfo', 'winerror 10053', 'winerror 10054', 'winerror 10060',
    )):
        return (
            'connection_error',
            'connection',
            'Falha de rede ao alcançar os servidores externos do Google Gemini (o sistema local do ULTRON está operacional). Verifique sua internet e tente novamente.',
        )
    provider_status = str(getattr(exc, 'status', '')).upper()
    if provider_status == 'UNAVAILABLE' or re.search(r'\b(?:502|503|504)\b', raw) or any(token in raw for token in (
        '500 internal', 'internal server error', 'service unavailable',
        'bad gateway', 'overloaded', 'high demand',
    )):
        return (
            'service_unavailable',
            'transient',
            'Os servidores externos do Google Gemini estão temporariamente sobrecarregados ou fora do ar. O sistema local do ULTRON está funcionando normalmente — aguarde alguns instantes e tente novamente.',
        )
    if context == 'live':
        return (
            'operation_failed',
            'internal',
            'A API externa Live do Google Gemini recusou ou encerrou a conexão (o sistema local do ULTRON está funcionando normalmente). Confira a chave API no Painel ou tente novamente em instantes.',
        )
    return (
        'operation_failed',
        'internal',
        'O provedor externo do Google não conseguiu concluir a solicitação no momento (o sistema local do ULTRON está operacional). Confira a configuração e tente novamente.',
    )


def get_active_api_key() -> tuple[str | None, str]:
    with LOCK:
        try:
            secret = read_secrets()
        except RuntimeError:
            secret = {}
        entries, active_id = _sync_key_bank_locked(secret)
        if not active_id:
            return None, ''
        entry = next((e for e in entries if e['id'] == active_id), None)
        return (active_id, entry['key']) if entry else (None, '')


def add_api_key(api_key: str, label: str = '', make_active: bool = True, status: str = 'untested') -> dict:
    if not _is_usable_raw_key(api_key):
        raise ValueError('Informe uma chave API válida.')
    clean_key = api_key.strip()
    clean_label = str(label or '').strip()[:80]
    clean_status = status if status in _KEY_STATUSES else 'untested'
    with LOCK:
        try:
            secret = read_secrets()
        except RuntimeError:
            secret = {}
        entries, active_id = _sync_key_bank_locked(secret)
        if len(entries) >= 50 and not any(e['key'] == clean_key for e in entries):
            raise ValueError('Limite máximo de 50 chaves no banco atingido.')
        existing = next((e for e in entries if e['key'] == clean_key), None)
        if existing:
            if clean_label:
                existing['label'] = clean_label
            if status in _KEY_STATUSES:
                existing['status'] = clean_status
            if make_active or not active_id:
                secret['active_key_id'] = existing['id']
        else:
            new_id = f'key-{uuid.uuid4().hex[:8]}'
            entries.append({
                'id': new_id,
                'label': clean_label or ('Chave Principal' if not entries else f'Chave {len(entries) + 1}'),
                'key': clean_key,
                'status': clean_status,
                'last_checked_at': _utc_now_iso() if clean_status != 'untested' else '',
            })
            secret['api_keys'] = entries
            if make_active or not active_id:
                secret['active_key_id'] = new_id
        _sync_key_bank_locked(secret)
        write_secrets(secret)
        _refresh_env_api_keys(secret.get('google_key', ''))
        return get_config()


def activate_api_key(key_id: str, *, repair_from: str | None = None) -> dict:
    clean_id = str(key_id or '').strip()
    with LOCK:
        try:
            secret = read_secrets()
        except RuntimeError:
            secret = {}
        entries, active_id = _sync_key_bank_locked(secret)
        target = _activation_target(entries, active_id, clean_id, repair_from)
        secret['active_key_id'] = target['id']
        _sync_key_bank_locked(secret)
        write_secrets(secret)
        _refresh_env_api_keys(secret.get('google_key', ''))
        return get_config()


def remove_api_key(key_id: str) -> dict:
    clean_id = str(key_id or '').strip()
    with LOCK:
        try:
            secret = read_secrets()
        except RuntimeError:
            secret = {}
        entries, active_id = _sync_key_bank_locked(secret)
        remaining = [e for e in entries if e['id'] != clean_id]
        if len(remaining) == len(entries):
            raise ValueError('Chave não encontrada no banco.')
        secret['api_keys'] = remaining
        if active_id == clean_id:
            secret.pop('active_key_id', None)
            secret.pop('google_key', None)
        _sync_key_bank_locked(secret)
        write_secrets(secret)
        _refresh_env_api_keys(secret.get('google_key', ''))
        return get_config()


def _update_key_status_locked(secret: dict, key_or_id: str, status: str) -> bool:
    if status not in _KEY_STATUSES or not key_or_id:
        return False
    entries, _ = _sync_key_bank_locked(secret)
    updated = False
    now = _utc_now_iso()
    for entry in entries:
        if entry['id'] == key_or_id or entry['key'] == key_or_id:
            entry['status'] = status
            entry['last_checked_at'] = now
            updated = True
    return updated


def failover_to_next_api_key(
    failed_key: str | None, reason_code: str = 'rate_limit', *, excluded_keys: set[str] | None = None,
) -> dict | None:
    """Marca a chave que falhou e promove automaticamente a próxima chave saudável do banco."""
    fail_status = 'invalid' if reason_code in ('invalid_api_key', 'missing_api_key') else 'rate_limit'
    with LOCK:
        try:
            secret = read_secrets()
        except RuntimeError:
            secret = {}
        entries, _ = _sync_key_bank_locked(secret)
        if not entries:
            return None

        failed_clean = str(failed_key or '').strip()
        if failed_clean:
            _update_key_status_locked(secret, failed_clean, fail_status)

        excluded = (excluded_keys or set()) | {failed_clean}
        others = [e for e in entries if e['key'] not in excluded]
        # Para service_unavailable, também considerar chaves com status 'rate_limit'
        # pois rate_limit é transitório e pode ter se recuperado desde então.
        if reason_code == 'service_unavailable':
            candidate = next(
                (e for e in others if e.get('status') in ('available', 'untested', 'rate_limit')),
                None,
            )
        else:
            candidate = next((e for e in others if e.get('status') == 'available'), None)
            if candidate is None:
                candidate = next((e for e in others if e.get('status') == 'untested'), None)

        if candidate is None:
            _sync_key_bank_locked(secret)
            write_secrets(secret)
            return None

        secret['active_key_id'] = candidate['id']
        _sync_key_bank_locked(secret)
        write_secrets(secret)
        _refresh_env_api_keys(candidate['key'])
        return {
            'id': candidate['id'],
            'label': candidate['label'],
            'masked': mask_api_key(candidate['key']),
            'key': candidate['key'],
            'reason': reason_code,
        }


def restore_key_status_if_active(api_key: str | None, status: str = 'available') -> bool:
    """Restaura o status da chave ativa no cofre quando um modelo fallback responde com sucesso."""
    clean_key = str(api_key or '').strip()
    if not clean_key or status not in _KEY_STATUSES:
        return False
    with LOCK:
        try:
            secret = read_secrets()
        except RuntimeError:
            return False
        entries, active_id = _sync_key_bank_locked(secret)
        target = next((e for e in entries if e.get('id') == active_id and e.get('key') == clean_key), None)
        if not target or target.get('status') == status:
            return False
        _update_key_status_locked(secret, clean_key, status)
        _sync_key_bank_locked(secret)
        write_secrets(secret)
        return True


def pop_last_test_key_meta():
    meta = getattr(_LAST_TEST_KEY_META, 'value', None)
    _LAST_TEST_KEY_META.value = None
    return dict(meta) if isinstance(meta, dict) else None


def _probe_live_model(client, live_model, timeout_s=12.0):
    """Valida conectividade e cota via endpoint WebSocket Live (ex.: gemini-3.8-live)."""
    live_connect = getattr(getattr(getattr(client, 'aio', None), 'live', None), 'connect', None)
    if not callable(live_connect):
        return False, None
    target = live_model if str(live_model).startswith('models/') else f'models/{live_model}'

    async def _connect_once():
        cfg = {'response_modalities': ['AUDIO']}
        if 'thinking' in target.lower() or 'extended' in target.lower():
            cfg['thinking_config'] = {'thinking_level': 'MEDIUM'}
        async with live_connect(model=target, config=cfg) as _session:
            return True

    async def _bounded():
        return await asyncio.wait_for(_connect_once(), timeout=timeout_s)

    try:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return bool(asyncio.run(_bounded())), None
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            return bool(pool.submit(asyncio.run, _bounded()).result(timeout=timeout_s + 2.0)), None
    except Exception as live_exc:
        return False, live_exc


def test_api_key(api_key=None, key_id=None):
    _LAST_TEST_KEY_META.value = None
    target_id = None
    key = ''
    with LOCK:
        try:
            secret = read_secrets()
        except RuntimeError:
            secret = {}
        entries, active_id = _sync_key_bank_locked(secret)
        if key_id:
            entry = next((e for e in entries if e['id'] == str(key_id).strip()), None)
            if not entry:
                _LAST_TEST_KEY_META.value = {'auth_ok': False, 'code': 'key_not_found', 'category': 'auth'}
                return False, 'Chave não encontrada no banco.'
            target_id = entry['id']
            key = entry['key']
        elif _is_usable_raw_key(api_key):
            key = str(api_key).strip()
            existing = next((e for e in entries if e['key'] == key), None)
            target_id = existing['id'] if existing else None
        else:
            key = secret.get('google_key', '')
            target_id = active_id

    if not key:
        _LAST_TEST_KEY_META.value = {'auth_ok': False, 'code': 'missing_api_key', 'category': 'auth'}
        return False, 'Nenhuma chave Google configurada.'
    auth_ok = False
    validated_via_live = False
    try:
        from google import genai
        meta = _read_config_json()['app_settings']
        text_model = meta.get('text_model') or 'gemini-3.8-flash'
        live_model = meta.get('live_model') or 'gemini-3.8-live'
        http_opts = {'api_version': 'v1beta', 'timeout': 12000, 'retry_options': {'attempts': 1}}
        with genai.Client(http_options=http_opts, api_key=key) as client:
            next(iter(client.models.list(config={'page_size':1})), None)
            auth_ok = True
            if hasattr(client.models, 'generate_content'):
                try:
                    client.models.generate_content(
                        model=text_model,
                        contents='oi',
                        config={'max_output_tokens': 16},
                    )
                except Exception as primary_exc:
                    primary_code, _, _ = classify_provider_error(primary_exc, context='test_key')
                    if primary_code == 'invalid_api_key':
                        auth_ok = False
                        raise
                    live_ok, live_exc = _probe_live_model(client, live_model, timeout_s=12.0)
                    if live_ok:
                        validated_via_live = True
                    else:
                        if live_exc is not None:
                            live_code, _, _ = classify_provider_error(live_exc, context='test_key')
                            if live_code == 'invalid_api_key':
                                auth_ok = False
                                raise live_exc
                            if live_code == 'rate_limit':
                                raise live_exc
                        raise primary_exc
        if target_id:
            with LOCK:
                try:
                    secret = read_secrets()
                except RuntimeError:
                    secret = {}
                if _update_key_status_locked(secret, target_id, 'available'):
                    write_secrets(secret)
        _LAST_TEST_KEY_META.value = {'auth_ok': True, 'code': '', 'category': 'ok'}
        if validated_via_live:
            return True, f'Conexão e cota da chave API validadas com sucesso no Google Gemini (via {live_model}).'
        return True, 'Conexão e cota da chave API validadas com sucesso no Google Gemini.'
    except Exception as exc:
        code, category, msg = classify_provider_error(exc, context='test_key')
        _LAST_TEST_KEY_META.value = {'auth_ok': bool(auth_ok), 'code': code, 'category': category}
        if target_id and code in ('rate_limit', 'invalid_api_key'):
            new_status = 'rate_limit' if code == 'rate_limit' else 'invalid'
            with LOCK:
                try:
                    secret = read_secrets()
                except RuntimeError:
                    secret = {}
                if _update_key_status_locked(secret, target_id, new_status):
                    write_secrets(secret)
        if auth_ok and category == 'timeout':
            return False, 'A chave autenticou no Google, mas o teste no modelo excedeu o tempo limite nos servidores do Google. O sistema do ULTRON está funcionando normalmente; tente novamente em instantes.'
        if auth_ok and code == 'service_unavailable':
            return False, 'A chave autenticou com sucesso, mas os servidores externos do Google Gemini estão temporariamente sobrecarregados (503). O motor do ULTRON está funcionando normalmente — a instabilidade é do lado do Google; tente testar novamente em instantes.'
        if code != 'operation_failed':
            return False, msg
        if auth_ok:
            return False, 'A chave autenticou com sucesso no Google, mas o endpoint de texto do Google não completou o teste agora. O sistema do ULTRON está operacional; tente novamente em instantes.'
        return False, 'O Google Gemini recusou a conexão da API neste momento (problema externo no provedor ou na chave/cota/rede). O sistema do ULTRON está funcionando normalmente; confira sua chave e tente novamente.'
