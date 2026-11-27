"""Identidades internas fixas, nomes/vozes/Souls definidos pelo comprador."""
import re
import unicodedata
from urllib.parse import parse_qs, urlparse

_SWITCH_VERB_RE = (
    r'(?:chama|chame|chamar|chamo|tenta chamar|pode chamar|consegue chamar|'
    r'ativa|ative|ativar|troca|troque|trocar|muda|mude|mudar|'
    r'passa|passe|passar|coloca|coloque|colocar|bota|bote|botar|'
    r'volta|volte|voltar|transforma|transforme|transformar|vira|vire|virar|'
    r'fala com|fale com|falar com|conversar com|conversa com|converse com|'
    r'passa a vez|passe a vez|passar a vez|passa a palavra|passe a palavra|passar a palavra|'
    r'devolve|devolva|devolver|traz|traze|trazer|manda|'
    r'quero|queria)'
)


def _normalized(text):
    value = ''.join(c for c in unicodedata.normalize('NFD', (text or '').lower())
                    if unicodedata.category(c) != 'Mn')
    return ' '.join(re.sub(r'[,.!?;:]', ' ', value).split())


def is_negated_persona_switch(text):
    """Retorna True somente quando houver negação direta do verbo de troca (ex.: 'não troque para Aurora')."""
    clean = _normalized(text or '')
    if not clean:
        return False
    return bool(
        re.search(
            r'\b(?:nao|nunca|jamais|nem|sem)\s+(?:me\s+|vai\s+|pode\s+)?' + _SWITCH_VERB_RE + r'\b',
            clean,
        )
    )


def requested_persona(text):
    """Menção casual ou negativa não autoriza trocar o agente ativo."""
    import elo_config
    clean = _normalized(text or '')
    if not clean:
        return None
    if is_negated_persona_switch(clean):
        return None
    # Perguntas puramente informativas sobre quem/qual/por que sem verbo de comando
    if re.search(r'^\s*(?:quem|qual|quando|onde|porque|por que)\s+(?:e|foi|seria)\b', clean):
        return None

    cfg = elo_config.get_config()
    aliases = {
        'ultron': 'elo',
        'jinx': 'maya',
        'elo': 'elo',
        'ello': 'elo',
        'helo': 'elo',
        'helio': 'elo',
        'ele': 'elo',
        'maya': 'maya',
        'maia': 'maya',
    }
    custom = {_normalized(cfg['agent_name']): 'elo', _normalized(cfg['maya_name']): 'maya'}
    if _normalized(cfg['agent_name']) != _normalized(cfg['maya_name']):
        for name, persona in custom.items():
            if name and name not in aliases:
                aliases[name] = persona

    # Deslizes fonéticos do ASR quando o usuário pede para chamar o ULTRON ("chama o ela", "chamo ela", "volta pro ela")
    if re.search(r'\b' + _SWITCH_VERB_RE + r'\s+(?:o|pro|para o|com o|a vez pro|de volta pro|de novo pro)\s+ela\b', clean) or clean in ('chamo ela', 'chama ela ai', 'volta pro ela', 'volta para o ela', 'chama a ela', 'fala com o ela'):
        return 'elo'

    for name in sorted(aliases, key=len, reverse=True):
        escaped = re.escape(name)
        if clean in (name, f'so {name}', f'vem {name}', f'ola {name}', f'oi {name}'):
            return aliases[name]
        if re.search(
            r'\b' + _SWITCH_VERB_RE + r'(?:\s+(?:para|pra|pro|com|a|o|na|no|em|de|a\s+vez|de\s+volta|de\s+novo)){0,3}\s+' + escaped + r'\b',
            clean,
        ):
            return aliases[name]
    return None


def persona_from_path(path):
    selected = parse_qs(urlparse(path).query).get('persona', ['elo'])[0]
    return 'maya' if selected == 'maya' else 'elo'


def persona_voice(persona, elo_voice):
    import elo_config
    return elo_config.get_config()['maya_voice'] if persona == 'maya' else elo_voice


def persona_prompt():
    import elo_config
    return elo_config.get_soul('maya')
