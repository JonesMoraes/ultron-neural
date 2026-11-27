"""Consultas textuais externas usadas pelo Gemini como uma ferramenta de análise."""
import hashlib
import logging
import threading
import time

import requests


PROVIDERS = {
    'openrouter': ('https://openrouter.ai/api/v1/chat/completions', 'openai/gpt-oss-120b'),
    'groq': ('https://api.groq.com/openai/v1/chat/completions', 'openai/gpt-oss-120b'),
}
DEFAULT_PRIORITY = 'openrouter'
_COOLDOWNS = {}
_LOCK = threading.Lock()
_LOG = logging.getLogger(__name__)


def update_settings(current, updates):
    if not isinstance(updates, dict):
        raise ValueError('Configuração de raciocínio inválida.')
    priority = updates.get('priority', current.get('priority', DEFAULT_PRIORITY))
    if priority not in tuple(PROVIDERS):
        raise ValueError('Provedor de raciocínio inválido.')
    saved = {'enabled': updates.get('enabled', current.get('enabled')) is True, 'priority': priority}
    for name, (_, default_model) in PROVIDERS.items():
        previous = current.get(name, {})
        changes = updates.get(name, {})
        if not isinstance(changes, dict):
            raise ValueError('Configuração do provedor inválida.')
        model = changes.get('model', previous.get('model', default_model))
        key = changes.get('key', previous.get('key', ''))
        if not isinstance(model, str) or len(model) > 200:
            raise ValueError('Modelo de raciocínio inválido.')
        if not isinstance(key, str) or len(key) > 1000 or any(c.isspace() for c in key.strip()):
            raise ValueError('Chave de raciocínio inválida.')
        saved[name] = {'model': model.strip() or default_model, 'key': key.strip()}
    return saved


def public_settings(current):
    settings = update_settings(current, {})
    for name in PROVIDERS:
        settings[name]['has_key'] = bool(settings[name].pop('key'))
    return settings


def consult(task, settings):
    if settings.get('enabled') is not True:
        return 'Raciocínio externo desativado. Prossiga com a análise no Gemini.'
    priority = settings.get('priority', DEFAULT_PRIORITY)
    order = sorted(PROVIDERS, key=lambda name: name != priority)
    for name in order:
        url, model = PROVIDERS[name]
        provider = settings.get(name, {})
        key = provider.get('key')
        if not key:
            continue
        model = provider.get('model') or model
        bucket = name, model, hashlib.sha256(key.encode()).digest()
        with _LOCK:
            now = time.monotonic()
            for expired in [item for item, deadline in _COOLDOWNS.items() if deadline <= now]:
                del _COOLDOWNS[expired]
            if bucket in _COOLDOWNS:
                continue
        try:
            response = requests.post(
                url,
                headers={'Authorization': f'Bearer {key}'},
                json={
                    'model': model,
                    'messages': [
                        {'role': 'system', 'content': 'Analise a tarefa e retorne conclusões verificáveis e ressalvas relevantes.'},
                        {'role': 'user', 'content': task},
                    ],
                    'max_completion_tokens': 4096,
                },
                timeout=(3, 15),
                allow_redirects=False,
            )
            if response.status_code in (402, 429):
                try:
                    delay = max(1, min(int(response.headers.get('Retry-After', 60)), 3600))
                except ValueError:
                    delay = 60
                with _LOCK:
                    _COOLDOWNS[bucket] = time.monotonic() + delay
            if response.status_code != 200:
                _LOG.info('Raciocínio %s indisponível (HTTP %s).', name, response.status_code)
                continue
            content = response.json()['choices'][0]['message']['content']
            if isinstance(content, str) and content.strip():
                return content.strip()
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError):
            _LOG.info('Raciocínio %s sem resposta utilizável.', name)
    return 'Provedores de raciocínio indisponíveis. Prossiga com a análise no Gemini.'

_MODEL_ENDPOINTS = {
    'openrouter': ('https://openrouter.ai/api/v1/key', 'https://openrouter.ai/api/v1/models?output_modalities=text'),
    'groq': (None, 'https://api.groq.com/openai/v1/models'),
}


def test_provider_key(provider, key):
    """Confere autenticação e lista modelos sem executar inferência."""
    import re

    if provider not in _MODEL_ENDPOINTS:
        return 400, {'ok': False, 'error': 'Provedor inválido.'}
    if not key:
        return 400, {'ok': False, 'error': 'Nenhuma chave salva. Cole uma chave para testar.'}
    if not isinstance(key, str) or re.fullmatch(r'[!-~]{1,1000}', key) is None:
        return 400, {'ok': False, 'error': 'Formato de chave inválido.'}
    auth_url, models_url = _MODEL_ENDPOINTS[provider]
    try:
        for url in filter(None, (auth_url, models_url)):
            # OpenRouter's catalog is public. Validate the key at its account endpoint.
            headers = {} if auth_url and url == models_url else {'Authorization': f'Bearer {key}'}
            response = requests.get(url, headers=headers, allow_redirects=False, timeout=(3, 7))
            status = response.status_code
            if status in (401, 403):
                return status, {'ok': False, 'error': 'Chave recusada pelo provedor. Confira a chave e as permissões.'}
            if status == 429:
                return status, {'ok': False, 'error': 'Limite de consultas atingido. Tente novamente mais tarde.'}
            if status != 200:
                return 502, {'ok': False, 'error': f'O provedor retornou HTTP {status}.'}
        data = response.json().get('data')
        if not isinstance(data, list):
            raise ValueError('Invalid model list')
    except requests.Timeout:
        return 504, {'ok': False, 'error': 'O provedor demorou para responder.'}
    except (requests.RequestException, ValueError, AttributeError):
        return 502, {'ok': False, 'error': 'Não foi possível consultar o provedor.'}

    models = {}
    for item in data:
        if not isinstance(item, dict):
            continue
        ident = item.get('id')
        if not isinstance(ident, str) or not 0 < len(ident) <= 200 or item.get('active') is False:
            continue
        if provider == 'groq' and re.search(r'whisper|(?:^|[/-])(?:tts|orpheus|guard|safeguard)(?:[/-]|$)', ident, re.I):
            continue
        label = item.get('name')
        # Never serialize the credential, even if an upstream response echoes it.
        if key in ident or (isinstance(label, str) and key in label):
            continue
        models[ident] = label[:200] if isinstance(label, str) and label else ident
    return 200, {'ok': True, 'models': [
        {'id': ident, 'name': label}
        for ident, label in sorted(models.items(), key=lambda entry: entry[1].casefold())
    ]}
