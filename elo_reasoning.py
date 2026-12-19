"""Consultas textuais externas usadas pelo Gemini como uma ferramenta de análise."""
import hashlib
import logging
import threading
import time

import requests


PROVIDERS = {
    'openai': ('https://api.openai.com/v1/chat/completions', 'gpt-4.1-mini'),
    'anthropic': ('https://api.anthropic.com/v1/messages', 'claude-sonnet-4-6'),
    'deepseek': ('https://api.deepseek.com/chat/completions', 'deepseek-flash'),
    'huggingface': ('https://router.huggingface.co/v1/chat/completions', 'openai/gpt-oss-120b'),
    'nvidia': ('https://integrate.api.nvidia.com/v1/chat/completions', 'nvidia/nemotron-3.5-bolt-e4b'),
    'vercel': ('https://ai-gateway.vercel.sh/v1/chat/completions', 'openai/gpt-oss-120b'),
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
    chat_provider = updates.get('chat_provider', current.get('chat_provider', 'gemini'))
    if chat_provider not in ('gemini', 'openai', 'anthropic'):
        raise ValueError('Provedor de chat inválido.')
    saved['chat_provider'] = chat_provider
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


def _headers(provider, key):
    if provider == 'anthropic':
        return {'x-api-key': key, 'anthropic-version': '2023-06-01'}
    return {'Authorization': f'Bearer {key}'}


def _request_reply(provider, key, model, text, instruction, history=None):
    url = PROVIDERS[provider][0]
    messages = list(history or []) + [{'role': 'user', 'content': text}]
    body = {'model': model, 'messages': messages}
    if provider == 'anthropic':
        body.update(system=instruction, max_tokens=4096)
    else:
        messages.insert(0, {'role': 'system', 'content': instruction})
        body['max_completion_tokens' if provider in ('openai', 'groq', 'openrouter') else 'max_tokens'] = 4096
    return requests.post(url, headers=_headers(provider, key), json=body,
                         timeout=(3, 45), allow_redirects=False)


def _reply_text(provider, response):
    data = response.json()
    if provider == 'anthropic':
        return '\n'.join(part['text'] for part in data['content'] if part.get('type') == 'text')
    return data['choices'][0]['message']['content']


def chat_reply(provider, config, text, persona, history=None):
    key = config.get('key')
    if not key:
        raise ValueError('Salve uma chave para o provedor selecionado.')
    instruction = config.get('system_instruction')
    if not isinstance(instruction, str) or not instruction.strip():
        instruction = f'Você é {persona}. Responda no idioma do usuário.'
    instruction = instruction.strip()[:24000]
    messages = []
    for turn in (history or [])[-28:]:
        if not isinstance(turn, dict) or turn.get('role') not in ('user', 'assistant'):
            continue
        content = turn.get('content')
        if isinstance(content, str) and content.strip():
            messages.append({'role': turn['role'], 'content': content[:12000]})
    messages.append({'role': 'user', 'content': text})
    response = _request_reply(provider, key, config.get('model') or PROVIDERS[provider][1],
                              text, instruction, messages[:-1])
    if response.status_code != 200:
        raise ValueError(f'{provider} retornou HTTP {response.status_code}. Confira a chave, o modelo e o saldo no painel.')
    reply = _reply_text(provider, response)
    if not isinstance(reply, str) or not reply.strip():
        raise ValueError('O provedor retornou uma resposta vazia.')
    return reply.strip()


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
            response = _request_reply(name, key, model, task, 'Analise a tarefa e retorne conclusões verificáveis e ressalvas relevantes.')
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
            content = _reply_text(name, response)
            if isinstance(content, str) and content.strip():
                return content.strip()
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError):
            _LOG.info('Raciocínio %s sem resposta utilizável.', name)
    return 'Provedores de raciocínio indisponíveis. Prossiga com a análise no Gemini.'

_MODEL_ENDPOINTS = {
    'openai': (None, 'https://api.openai.com/v1/models'),
    'anthropic': (None, 'https://api.anthropic.com/v1/models'),
    'deepseek': (None, 'https://api.deepseek.com/models'),
    'huggingface': ('https://huggingface.co/api/whoami-v2', 'https://router.huggingface.co/v1/models'),
    'vercel': ('https://ai-gateway.vercel.sh/v1/credits', 'https://ai-gateway.vercel.sh/v1/models'),
    'nvidia': (None, 'https://integrate.api.nvidia.com/v1/models'),
    'openrouter': ('https://openrouter.ai/api/v1/key', 'https://openrouter.ai/api/v1/models?output_modalities=text'),
    'groq': (None, 'https://api.groq.com/openai/v1/models'),
}


def test_provider_key(provider, key):
    """Confere a credencial antes de oferecer o catálogo de modelos."""
    import re

    if provider not in _MODEL_ENDPOINTS:
        return 400, {'ok': False, 'error': 'Provedor inválido.'}
    if not key:
        return 400, {'ok': False, 'error': 'Nenhuma chave salva. Cole uma chave para testar.'}
    if not isinstance(key, str) or re.fullmatch(r'[!-~]{1,1000}', key) is None:
        return 400, {'ok': False, 'error': 'Formato de chave inválido.'}
    auth_url, models_url = _MODEL_ENDPOINTS[provider]
    try:
        if provider == 'nvidia':
            # The NVIDIA catalog is public. Probe a single token to authenticate.
            probe = requests.post(PROVIDERS[provider][0], headers=_headers(provider, key),
                                  json={'model': PROVIDERS[provider][1], 'messages': [{'role': 'user', 'content': 'OK'}], 'max_tokens': 1},
                                  timeout=(3, 12), allow_redirects=False)
            if probe.status_code != 200:
                code = probe.status_code
                return code if code in (401, 402, 403, 429) else 502, {'ok': False, 'error': f'NVIDIA retornou HTTP {code} no teste de inferência.'}
        for url in filter(None, (auth_url, models_url)):
            # OpenRouter's catalog is public. Validate the key at its account endpoint.
            headers = {} if auth_url and url == models_url else _headers(provider, key)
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


# O nome comeca com "test_", mas nao e um teste: impede o pytest de coleta-lo
# quando um modulo de teste o importa.
test_provider_key.__test__ = False
