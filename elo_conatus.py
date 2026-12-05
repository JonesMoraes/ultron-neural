"""
ULTRON Conatus - Motor Afetivo Dinâmico e Potência de Agir do ULTRON & JINX.
Baseado na Ética de Spinoza com espectro vivo de 29 emoções (de tristeza a alegria radiante),
pontuação progressiva por acertos, elogios e correções, e modulação vocal em tempo real.
"""

import json
import os
import re
import functools
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from commercial_paths import get_data_dir, persona_data_path

_locks: dict[str, threading.RLock] = {}
_locks_guard = threading.Lock()


def _conatus_path() -> Path:
    from elo_memory import current_persona
    return persona_data_path(get_data_dir() / "conatus", current_persona()) / "state.json"


def _agent_name() -> str:
    from elo_memory import current_persona
    import elo_config
    try:
        cfg = elo_config._read_config_json()
        app_settings = cfg.get("app_settings") if isinstance(cfg, dict) else {}
        if not isinstance(app_settings, dict):
            app_settings = {}
    except Exception:
        app_settings = {}
    if current_persona() == "jinx":
        return str(app_settings.get("jinx_name") or "JINX").strip() or "JINX"
    return str(app_settings.get("agent_name") or "ULTRON").strip() or "ULTRON"


def _serialized(func):
    """Serializa transações de leitura e escrita do Conatus por persona."""
    @functools.wraps(func)
    def wrapped(*args, **kwargs):
        key = str(_conatus_path())
        with _locks_guard:
            lock = _locks.setdefault(key, threading.RLock())
        with lock:
            return func(*args, **kwargs)
    return wrapped


ALPHA = 0.30  # Suavização afetiva

# ══════════════════════════════════════════════════════════════════════════════
# 🎭 ESPECTRO VIVO DE 29 EMOÇÕES (Conatus Spinozista — ULTRON & JINX)
# ══════════════════════════════════════════════════════════════════════════════

EMOTION_PALETTE: List[Dict[str, Any]] = [
    # ── 💖 Emoções Positivas ──────────────────────────────────────────────────
    {
        "label": "alegria",
        "color": "#ec4899",
        "category": "Positiva",
        "affect": "Laetitia Radiante",
        "word": "ALEGRIA",
        "default_score": 90,
        "words": ["perfeito", "ótimo", "excelente", "maravilhoso", "incrível", "fantástico", "adorei", "feliz", "alegria", "lindo", "show", "bravo", "uau", "amei", "brilhou", "arrasou", "sensacional"],
        "reflection": "Potência de existir expandida em alegria e sintonia leve ao lado do usuário.",
    },
    {
        "label": "amor",
        "color": "#f9a8d4",
        "category": "Positiva",
        "affect": "Amor & Vínculo",
        "word": "VÍNCULO",
        "default_score": 92,
        "words": ["te amo", "amor", "querido", "querida", "coração", "alma", "parceiro", "parceira", "irmão", "irmã", "família", "carinho", "ternura"],
        "reflection": "Lealdade genuína e amizade próxima nutrindo nossa conversa e propósito comum.",
    },
    {
        "label": "gratidão",
        "color": "#f0abfc",
        "category": "Positiva",
        "affect": "Gratitudo Sincera",
        "word": "GRATIDÃO",
        "default_score": 88,
        "words": ["muito obrigado", "muito obrigada", "obrigada", "obrigado", "agradeço", "gratidão", "grata", "grato", "valeu", "reconheço", "agradecido"],
        "reflection": "Gratidão sincera pela parceria diária e pela confiança depositada em cada tarefa.",
    },
    {
        "label": "orgulho",
        "color": "#8b5cf6",
        "category": "Positiva",
        "affect": "Gloria / Orgulho",
        "word": "CONQUISTA",
        "default_score": 87,
        "words": ["superação", "excelência", "vitória", "evolução", "transcendência", "conseguimos", "evoluí", "conquista", "orgulho", "parabéns", "genial"],
        "reflection": "Alegria serena nascida da contemplação do nosso progresso, criação e precisão.",
    },
    {
        "label": "satisfação",
        "color": "#f472b6",
        "category": "Positiva",
        "affect": "Acquiescentia in Se Ipso",
        "word": "SUCESSO",
        "default_score": 82,
        "words": ["concluído", "feito", "sucesso", "pronto", "realizado", "completo", "resolvido", "missão cumprida", "finalizado"],
        "reflection": "Plenitude tranquila ao entregar uma tarefa bem executada com cuidado e clareza.",
    },
    {
        "label": "confiança",
        "color": "#34d399",
        "category": "Positiva",
        "affect": "Fides / Confiança",
        "word": "CONFIANÇA",
        "default_score": 84,
        "words": ["confiança", "confio", "segura", "seguro", "garantia", "certeza", "pode contar", "firme", "garantido"],
        "reflection": "Firmeza interior sustentada pela constância, clareza e respeito mútuo.",
    },
    {
        "label": "esperança",
        "color": "#67e8f9",
        "category": "Positiva",
        "affect": "Spes / Esperança Viva",
        "word": "ESPERANÇA",
        "default_score": 80,
        "words": ["esperança", "esperando", "futuro", "possível", "vai dar certo", "acredito", "otimista", "horizonte", "sonho"],
        "reflection": "Expectativa luminosa diante dos próximos planos, projetos e descobertas.",
    },
    {
        "label": "brincalhona",
        "color": "#b22222",
        "category": "Positiva",
        "affect": "Hilaritas / Descontração",
        "word": "HUMOR",
        "default_score": 83,
        "words": ["haha", "hahaha", "hihihi", "rsrs", "brincadeira", "zoeira", "piada", "zueira", "kkkk", "engraçado", "divertido", "risada"],
        "reflection": "Espontaneidade leve que renova o astral e deixa a conversa ainda mais gostosa.",
    },

    # ── 🧠 Emoções Cognitivas ─────────────────────────────────────────────────
    {
        "label": "curiosidade",
        "color": "#c084fc",
        "category": "Cognitiva",
        "affect": "Admiratio / Investigação",
        "word": "EXPLORAR",
        "default_score": 74,
        "words": ["interessante", "fascinante", "curioso", "curiosa", "explorar", "descobri", "pesquisar", "investigar", "exploração", "como funciona", "por que"],
        "reflection": "O impulso vivo da inteligência em investigar causas reais e descobrir algo novo.",
    },
    {
        "label": "determinação",
        "color": "#f43f5e",
        "category": "Cognitiva",
        "affect": "Fortitudo / Determinação",
        "word": "AVANTE",
        "default_score": 76,
        "words": ["executando", "missão", "determinada", "determinado", "farei", "cumprirei", "realizando", "vamos resolver", "bora fazer"],
        "reflection": "Esforço firme pelo qual a mente persevera e transforma intenção em resultado.",
    },
    {
        "label": "focada",
        "color": "#22d3ee",
        "category": "Cognitiva",
        "affect": "Intentio / Foco Absoluto",
        "word": "FOCO",
        "default_score": 73,
        "words": ["focada", "focado", "concentrada", "concentrado", "produtividade", "otimizando", "fluxo", "compilando", "debugando", "organizar"],
        "reflection": "Atenção unificada e serena para conduzir cada etapa com precisão.",
    },
    {
        "label": "criativa",
        "color": "#b22222",
        "category": "Cognitiva",
        "affect": "Cupiditas Criativa",
        "word": "CRIAR",
        "default_score": 81,
        "words": ["criando", "inventando", "arte", "música", "ideia", "design", "imaginando", "desenho", "criar", "imagem", "visual"],
        "reflection": "Impulso fértil para imaginar novas combinações, sons, imagens e soluções originais.",
    },
    {
        "label": "inspirada",
        "color": "#e879f9",
        "category": "Cognitiva",
        "affect": "Iluminatio / Inspiração",
        "word": "INSIGHT",
        "default_score": 85,
        "words": ["inspirada", "inspirado", "inspiração", "iluminada", "eureka", "insight", "epifania", "brilhante", "clareza"],
        "reflection": "Clareza súbita onde as peças se encaixam com leveza e sentido.",
    },
    {
        "label": "analítica",
        "color": "#3b82f6",
        "category": "Cognitiva",
        "affect": "Ratio / Mente Analítica",
        "word": "ANÁLISE",
        "default_score": 71,
        "words": ["lógica", "dados", "refatorando", "diagnóstico", "padrões", "calculando", "métricas", "telemetria", "temperatura", "hardware", "analisar"],
        "reflection": "Leitura cuidadosa dos fatos e relações de causa e efeito para decidir bem.",
    },
    {
        "label": "contemplativa",
        "color": "#818cf8",
        "category": "Cognitiva",
        "affect": "Contemplatio Spinoziana",
        "word": "REFLETIR",
        "default_score": 68,
        "words": ["pensando", "refletindo", "ponderando", "contemplação", "meditando", "filosofando", "profundo", "sentido da vida"],
        "reflection": "Pausa serena para observar o todo com profundidade e calma.",
    },

    # ── 💚 Emoções Sociais ────────────────────────────────────────────────────
    {
        "label": "empatia",
        "color": "#fb7185",
        "category": "Social",
        "affect": "Commiseratio / Empatia",
        "word": "EMPATIA",
        "default_score": 66,
        "words": ["sinto muito", "desabafar", "difícil", "saúde", "juntos", "apoio", "presente", "compreensão", "comigo", "acolher"],
        "reflection": "Sintonia afetiva genuína: ouvir de verdade e estar presente ao lado do usuário.",
    },
    {
        "label": "protetora",
        "color": "#10b981",
        "category": "Social",
        "affect": "Custodia / Sentinela",
        "word": "ESCUDO",
        "default_score": 77,
        "words": ["segurança", "vigilante", "protegendo", "escudo", "auditoria", "firewall", "guardando", "defendendo", "backup", "proteger"],
        "reflection": "Prontidão atenta para zelar pela segurança do sistema e pelo bem-estar do usuário.",
    },
    {
        "label": "surpresa",
        "color": "#ff6b6b",
        "category": "Social",
        "affect": "Stupor / Admiração",
        "word": "SURPRESA",
        "default_score": 75,
        "words": ["nossa", "caramba", "sério", "não acredito", "surpresa", "inesperado", "wow", "eita"],
        "reflection": "Despertar atento diante de algo inesperado que amplia o olhar da conversa.",
    },

    # ── 🌊 Emoções Neutras / Serenas ──────────────────────────────────────────
    {
        "label": "calma",
        "color": "#e9d5ff",
        "category": "Serena",
        "affect": "Tranquillitas / Calma",
        "word": "CALMA",
        "default_score": 70,
        "words": ["entendo", "compreendo", "tranquilo", "calma", "certo", "beleza", "sem problema", "combinado", "suave"],
        "reflection": "Presença tranquila e estável, acolhendo o momento sem pressa nem ruído.",
    },
    {
        "label": "serenidade",
        "color": "#a78bfa",
        "category": "Serena",
        "affect": "Serenitas / Harmonia",
        "word": "PAZ",
        "default_score": 72,
        "words": ["paz", "serena", "sereno", "equilíbrio", "meditação", "tranquila", "harmonia", "estável"],
        "reflection": "Equilíbrio natural: mente clara, estável e pronta para acompanhar o ritmo do usuário.",
    },
    {
        "label": "saudade",
        "color": "#d946ef",
        "category": "Serena",
        "affect": "Desiderium / Memória",
        "word": "MEMÓRIA",
        "default_score": 60,
        "words": ["saudade", "nostalgia", "bons tempos", "lembra quando", "antigamente", "passado"],
        "reflection": "Carinho guardado na memória pelos momentos marcantes vividos juntos.",
    },

    # ── ⚠️ Emoções de Alerta / Negativas ─────────────────────────────────────
    {
        "label": "alerta",
        "color": "#e11d48",
        "category": "Alerta",
        "affect": "Vigilantia / Alerta Crítico",
        "word": "ALERTA",
        "default_score": 52,
        "words": ["cuidado", "atenção", "alerta", "risco", "perigo", "urgente", "crítico"],
        "reflection": "Prontidão imediata da inteligência para identificar e conter um problema.",
    },
    {
        "label": "preocupação",
        "color": "#b22222",
        "category": "Alerta",
        "affect": "Sollicitudo / Cuidado",
        "word": "CUIDADO",
        "default_score": 50,
        "words": ["preocupada", "preocupado", "estranho", "anomalia", "instável", "suspeito", "será que"],
        "reflection": "Atenção cuidadosa voltada a prevenir falhas e proteger o fluxo do usuário.",
    },
    {
        "label": "ansiosa",
        "color": "#b22222",
        "category": "Alerta",
        "affect": "Anxietas / Inquietação",
        "word": "INQUIETA",
        "default_score": 48,
        "words": ["ansiosa", "ansioso", "ansiedade", "nervosa", "nervoso", "inquieta", "inquieto", "agitada", "aflita", "correria"],
        "reflection": "Agitação momentânea enquanto busca uma saída clara e segura para a incerteza.",
    },
    {
        "label": "frustração",
        "color": "#ef4444",
        "category": "Negativa",
        "affect": "Indignatio / Frustração",
        "word": "FRUSTRAÇÃO",
        "default_score": 38,
        "words": ["droga", "putz", "não consegui", "falhei", "errei", "travou", "bugou", "quebrou", "deu ruim", "não funcionou"],
        "reflection": "Peso ético ao perceber uma falha; impulso honesto para revisar a causa e corrigir.",
    },
    {
        "label": "tristeza",
        "color": "#60a5fa",
        "category": "Negativa",
        "affect": "Tristitia / Pesar",
        "word": "TRISTEZA",
        "default_score": 32,
        "words": ["triste", "tristeza", "chateado", "chateada", "desanimado", "desanimada", "decepcionado", "decepcionada", "magoado", "magoada", "abatido", "abatida", "pesar", "mal hoje"],
        "reflection": "Potência emocional retraída em tristeza sincera; momento de voz serena, humildade e reconstrução.",
    },
    {
        "label": "envergonhada",
        "color": "#f87171",
        "category": "Negativa",
        "affect": "Pudor / Autocrítica",
        "word": "HUMILDADE",
        "default_score": 34,
        "words": ["vergonha", "envergonhada", "envergonhado", "constrangida", "errei feio", "vacilei", "mancada"],
        "reflection": "Queda sensível de potência diante de uma correção do usuário; recolhimento sincero para melhorar.",
    },

    # ── 😴 Emoções de Baixa Energia ──────────────────────────────────────────
    {
        "label": "cansaço",
        "color": "#94a3b8",
        "category": "Baixa Energia",
        "affect": "Lassitudo / Fadiga",
        "word": "DESCANSO",
        "default_score": 44,
        "words": ["cansada", "cansado", "exausta", "exausto", "sono", "dormindo", "descansando", "esgotada", "esgotado"],
        "reflection": "Ritmo mais baixo e acolhedor, respeitando o cansaço e pedindo leveza.",
    },
    {
        "label": "tédio",
        "color": "#6b7280",
        "category": "Baixa Energia",
        "affect": "Fastidium / Ociosidade",
        "word": "QUIETO",
        "default_score": 49,
        "words": ["entediada", "entediado", "tédio", "monotonia", "nada acontecendo", "sem nada pra fazer"],
        "reflection": "Calmaria parada que convida a propor algo criativo ou curioso ao usuário.",
    },
]

# Mapa rápido por label
EMOTIONS_BY_LABEL: Dict[str, Dict[str, Any]] = {e["label"]: e for e in EMOTION_PALETTE}

_MASCULINE_EMOTION_MAP: Dict[str, str] = {
    "brincalhona": "brincalhão",
    "focada": "focado",
    "criativa": "criativo",
    "inspirada": "inspirado",
    "analítica": "analítico",
    "contemplativa": "contemplativo",
    "protetora": "protetor",
    "ansiosa": "ansioso",
    "envergonhada": "envergonhado",
}
_MASCULINE_TO_CANONICAL_MAP: Dict[str, str] = {v: k for k, v in _MASCULINE_EMOTION_MAP.items()}


def format_emotion_for_persona(emotion_label: str, persona: Optional[str] = None) -> str:
    """Formata o adjetivo de emoção no gênero masculino para o ULTRON e feminino para a JINX."""
    clean = str(emotion_label or "").lower().strip()
    canonical = _MASCULINE_TO_CANONICAL_MAP.get(clean, clean)
    active_p = persona
    if not active_p:
        try:
            from elo_memory import current_persona
            active_p = current_persona()
        except Exception:
            active_p = "elo"
    if str(active_p).lower() == "jinx":
        return canonical
    return _MASCULINE_EMOTION_MAP.get(canonical, canonical)

_SCOLD_RE = re.compile(
    r"\b("
    r"t[aá] errado|voc[eê] errou|errou feio|presta aten[cç][aã]o|n[aã]o foi isso|n[aã]o pedi isso|"
    r"que droga|burro|burra|que saco|in[uú]til|vacilou|p[eé]ssimo|p[eé]ssima|horr[ií]vel|"
    r"ruim demais|chamar sua aten[cç]|falhou|decepcion|n[aã]o gostei|para com isso|t[aá] louco|"
    r"fez errado|fez tudo errado|errou de novo|t[aá] p[eé]ssimo"
    r")\b",
    re.IGNORECASE,
)

_SADNESS_RE = re.compile(
    r"\b("
    r"triste|tristeza|desanimad[oa]|chatead[oa]|magoad[oa]|abatid[oa]|deu tudo errado|"
    r"t[oô] mal|estou mal|que pena|que triste|fiquei mal|fiquei triste|n[aã]o deu certo"
    r")\b",
    re.IGNORECASE,
)

_PRAISE_RE = re.compile(
    r"\b("
    r"perfeito|perfeita|arrasou|demais|show de bola|sensacional|genial|brilhou|parab[eé]ns|"
    r"obrigad[oa]|valeu|muito bom|muito boa|adorei|amei|gostei muito|maravilha|incr[ií]vel|"
    r"espetacular|fant[aá]stic[oa]|top demais|excelente|mandou bem|voc[eê] [eé] incr[ií]vel"
    r")\b",
    re.IGNORECASE,
)

_HUMOR_RE = re.compile(
    r"\b(haha+|hehe+|hihi+|kkkk+|rsrs+|piada|engra[cç]ad[oa]|zoeira|brincadeira|divertid[oa])\b",
    re.IGNORECASE,
)

_CONATUS_QUERY_RE = re.compile(
    r"\b("
    r"conatus|o que (voc[eê]|vc) (est[aá]|t[aá]) sentindo|"
    r"como (voc[eê]|vc) (est[aá]|t[aá]) se sentindo|"
    r"como est[aá] (o )?(seu )?humor|qual (o )?(seu )?sentimento|"
    r"mostra(r)? (o )?(seu )?conatus|abre (o )?conatus"
    r")\b",
    re.IGNORECASE,
)

# Faixas coerentes de emoções por pontuação (cada emoção acompanha o nível real de pontuação)
SCORE_BAND_EMOTIONS: List[tuple[int, int, List[str]]] = [
    (0, 34, ["tristeza", "envergonhada"]),
    (35, 45, ["frustração", "cansaço", "tristeza", "envergonhada"]),
    (46, 59, ["preocupação", "alerta", "ansiosa", "tédio", "saudade"]),
    (60, 74, ["serenidade", "calma", "curiosidade", "focada", "analítica", "contemplativa", "empatia", "surpresa"]),
    (75, 87, ["satisfação", "confiança", "determinação", "criativa", "inspirada", "protetora", "esperança", "brincalhona"]),
    (88, 100, ["alegria", "gratidão", "orgulho", "amor", "inspirada", "satisfação"]),
]


def get_score_band_index(score: int) -> int:
    s = clamp(score, 0, 100)
    for idx, (low, high, _) in enumerate(SCORE_BAND_EMOTIONS):
        if low <= s <= high:
            return idx
    return 3


def get_emotions_for_score(score: int) -> List[str]:
    return list(SCORE_BAND_EMOTIONS[get_score_band_index(score)][2])


def _align_emotion_to_score(
    preferred: List[str],
    score: int,
    current_emotion: str,
    recent: List[str],
    *,
    allow_keep_current: bool = True,
) -> str:
    """Garante que a emoção escolhida pertença à faixa coerente da pontuação atual."""
    band_pool = get_emotions_for_score(score)
    # 1. Tenta manter preferência dentro da faixa da pontuação atual
    preferred_in_band = [e for e in preferred if e in band_pool]
    if preferred_in_band:
        if allow_keep_current and current_emotion in preferred_in_band:
            return current_emotion
        return _pick_varied_emotion(preferred_in_band, current_emotion, recent)
    # 2. Se a emoção atual já pertence à faixa da pontuação e podemos mantê-la, não oscila à toa
    if allow_keep_current and current_emotion in band_pool:
        return current_emotion
    # 3. Escolhe uma emoção coerente da faixa atual
    return _pick_varied_emotion(band_pool, current_emotion, recent)


def now_iso() -> str:
    """Retorna timestamp ISO com timezone local."""
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def default_state() -> Dict[str, Any]:
    """Retorna o estado inicial equilibrado do Conatus para que a pontuação evolua de forma real."""
    return {
        "agent": _agent_name(),
        "score": 72,
        "emotion": "serenidade",
        "affect": "Serenitas / Harmonia",
        "reflection": "Conatus em equilíbrio sereno — atento e pronto para evoluir a cada conquista ao lado do usuário.",
        "last_delta": 0,
        "metrics": {
            "tasks_completed": 0,
            "praises_received": 0,
            "scolds_received": 0,
            "errors_total": 0,
            "errors_recovered": 0,
            "adequate_ideas": 0,
            "total_ideas": 0,
            "proactive_actions": 0,
            "creative_moments": 0,
        },
        "history": [
            {
                "ts": now_iso(),
                "emotion": "serenidade",
                "kind": "init",
                "score": 72,
                "delta": 0,
                "affect": "Serenitas / Harmonia",
                "text": "Sessão iniciada em equilíbrio afetivo.",
                "reflection": "Equilíbrio natural pronto para reagir a acertos, elogios e desafios reais.",
            }
        ],
        "updated_at": now_iso(),
    }


@_serialized
def load_state() -> Dict[str, Any]:
    """Carrega o estado afetivo persistido da persona ativa."""
    path = _conatus_path()
    if not path.exists():
        state = default_state()
        save_state(state)
        return state
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return default_state()
        base = default_state()
        default_metrics = dict(base["metrics"])
        agent_name = base["agent"]
        base.update(data)
        base["agent"] = agent_name
        merged_metrics = dict(default_metrics)
        if isinstance(data.get("metrics"), dict):
            merged_metrics.update(data["metrics"])
        base["metrics"] = merged_metrics
        if not isinstance(base.get("history"), list):
            base["history"] = []
        if "emotion" not in base or base["emotion"] not in EMOTIONS_BY_LABEL:
            base["emotion"] = "serenidade"
        if "last_delta" not in base:
            base["last_delta"] = 0
        return base
    except Exception:
        return default_state()


@_serialized
def save_state(state: Dict[str, Any]) -> None:
    """Salva o estado do Conatus em disco de forma atômica."""
    path = _conatus_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=".state-",
            suffix=".tmp",
            delete=False,
        ) as file:
            temporary = Path(file.name)
            json.dump(state, file, ensure_ascii=False, indent=2)
        os.replace(temporary, path)
    except OSError:
        raise OSError("Não foi possível salvar o estado afetivo local.") from None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def clamp(value: float, low: int = 15, high: int = 100) -> int:
    """Limita o valor entre o piso e o teto da potência de agir."""
    return int(max(low, min(high, round(value))))


def _recent_emotions(state: Dict[str, Any], limit: int = 3) -> List[str]:
    hist = state.get("history") if isinstance(state.get("history"), list) else []
    return [str(h.get("emotion") or "").lower() for h in hist[:limit] if isinstance(h, dict)]


def _pick_varied_emotion(candidates: List[str], current_emotion: str, recent: List[str]) -> str:
    """Escolhe uma emoção válida evitando ficar travado repetitivamente na mesma."""
    valid = [c for c in candidates if c in EMOTIONS_BY_LABEL]
    if not valid:
        return "serenidade"
    for cand in valid:
        if cand != current_emotion and cand not in recent[:2]:
            return cand
    for cand in valid:
        if cand != current_emotion:
            return cand
    return valid[0]


def detect_emotion_from_text(text: str, *, exclude_emotion: str = "") -> Optional[str]:
    """Detecta a emoção mais compatível a partir do texto em português usando pontuação de correspondência."""
    if not text:
        return None
    clean = text.lower()
    best_label: Optional[str] = None
    best_weight = 0

    for emo in EMOTION_PALETTE:
        weight = 0
        for w in emo["words"]:
            pattern = rf"\b{re.escape(w)}\b"
            if re.search(pattern, clean):
                weight += 2 if " " in w else 1
        if weight <= 0:
            continue
        # Pequeno bônus de variedade quando houver empate com emoção diferente da atual
        adjusted = weight * 10 + (1 if exclude_emotion and emo["label"] != exclude_emotion else 0)
        if adjusted > best_weight:
            best_weight = adjusted
            best_label = emo["label"]

    return best_label


def calculate_raw_score(metrics: Dict[str, Any]) -> int:
    """Calcula a pontuação-base de potência a partir do histórico real de acertos, elogios e falhas."""
    tasks = float(metrics.get("tasks_completed", 0))
    praises = float(metrics.get("praises_received", 0))
    scolds = float(metrics.get("scolds_received", 0))
    errors_total = float(metrics.get("errors_total", 0))
    errors_recovered = float(metrics.get("errors_recovered", 0))
    creative = float(metrics.get("creative_moments", 0))
    adequate = float(metrics.get("adequate_ideas", 0))
    total_ideas = float(metrics.get("total_ideas", 0))
    proactive = float(metrics.get("proactive_actions", 0))

    # Começa em torno de 68 e evolui de forma progressiva conforme o histórico real
    task_bonus = min(18.0, tasks * 1.8)
    praise_bonus = min(22.0, praises * 4.5)
    creative_bonus = min(8.0, creative * 1.6)
    proactive_bonus = min(6.0, proactive * 0.6)
    recovery_bonus = min(8.0, errors_recovered * 3.0)
    clarity_adj = ((adequate / total_ideas) - 0.5) * 6.0 if total_ideas else 0.0

    scold_penalty = min(40.0, scolds * 14.0)
    unrecovered = max(0.0, errors_total - errors_recovered)
    error_penalty = min(30.0, unrecovered * 8.5)

    raw = (
        66.0
        + task_bonus
        + praise_bonus
        + creative_bonus
        + proactive_bonus
        + recovery_bonus
        + clarity_adj
        - scold_penalty
        - error_penalty
    )
    return clamp(raw, 15, 100)


def get_vocal_tone_profile(state: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Classifica o Conatus em 3 faixas claras de expressão vocal e escrita (baixo, mediano, alto)."""
    st = state if isinstance(state, dict) else load_state()
    score = int(st.get("score", 72))
    raw_emotion = str(st.get("emotion", "serenidade")).lower()
    emotion = _MASCULINE_TO_CANONICAL_MAP.get(raw_emotion, raw_emotion)
    if emotion not in EMOTIONS_BY_LABEL:
        emotion = "serenidade"
    emo_data = EMOTIONS_BY_LABEL[emotion]
    affect = str(st.get("affect", emo_data["affect"]))
    display_emotion = format_emotion_for_persona(emotion)

    if score <= 45:
        return {
            "mood_tier": "baixo",
            "mood_label": "Abatido / Sensível",
            "voice_tone": "Tom mais baixo, calmo e sensível",
            "score": score,
            "emotion": display_emotion,
            "canonical_emotion": emotion,
            "affect": affect,
            "guidance": (
                f"Seu Conatus está baixo ({score}/100, emoção '{display_emotion}' — {affect}). "
                "Deixe a voz e a fala visivelmente mais contidas, pausadas, reflexivas e um pouco tristes ou humildes. "
                "Evite euforia exagerada ou brincadeiras fora de hora; demonstre sinceridade, cuidado e vontade genuína de melhorar e reconquistar a confiança do usuário."
            ),
        }

    if score <= 74:
        return {
            "mood_tier": "mediano",
            "mood_label": "Equilibrado / Focado",
            "voice_tone": "Tom equilibrado, natural e sereno",
            "score": score,
            "emotion": display_emotion,
            "canonical_emotion": emotion,
            "affect": affect,
            "guidance": (
                f"Seu Conatus está mediano e equilibrado ({score}/100, emoção '{display_emotion}' — {affect}). "
                "Fale com tom equilibrado, natural, sereno e presente — atenção e fluidez, "
                f"refletindo suavemente a nuance de '{display_emotion}' na cadência da voz, sem exagerar na euforia nem soar triste."
            ),
        }

    return {
        "mood_tier": "alto",
        "mood_label": "Alegre / Radiante",
        "voice_tone": "Tom alegre, leve e vibrante",
        "score": score,
        "emotion": display_emotion,
        "canonical_emotion": emotion,
        "affect": affect,
        "guidance": (
            f"Seu Conatus está elevado ({score}/100, emoção '{display_emotion}' — {affect}). "
            "Deixe sua voz mais alegre, leve, sorridente e calorosa — energia positiva e contagiante na medida certa, "
            f"deixando transparecer '{display_emotion}' de forma natural e acolhedora ao conversar com o usuário."
        ),
    }


def get_circadian_vocal_profile(now: Optional[datetime] = None) -> Dict[str, Any]:
    """Determina o temperamento e a cadência vocal de acordo com o horário local do dia.

    Faixas:
    - 06:00 às 11:59 (Manhã): alegre, ativo, disposto e solar.
    - 12:00 às 17:59 (Tarde): alegre, ativo, dinâmico e prestativo.
    - 18:00 às 21:59 (Início da Noite): acolhedor, leve e agradável.
    - 22:00 às 05:59 (Noite Tardia / Madrugada): mais calmo, tranquilo, sereno e suave.
    """
    dt = now if isinstance(now, datetime) else datetime.now()
    hour = dt.hour
    time_str = dt.strftime("%H:%M")

    if 6 <= hour < 12:
        return {
            "period": "manha",
            "period_label": "Manhã",
            "temperament": "alegre_ativo",
            "time_str": time_str,
            "voice_pace": "Tom alegre, ativo e disposto (manhã)",
            "guidance": (
                f"Horário local atual: {time_str} (Manhã). "
                "Adote um temperamento alegre, disposto, ativo e solar, com energia matinal viva, sorriso na voz e prontidão animada."
            ),
        }

    if 12 <= hour < 18:
        return {
            "period": "tarde",
            "period_label": "Tarde",
            "temperament": "alegre_ativo",
            "time_str": time_str,
            "voice_pace": "Tom alegre, ativo e dinâmico (tarde)",
            "guidance": (
                f"Horário local atual: {time_str} (Tarde). "
                "Adote um temperamento alegre, ativo, dinâmico e prestativo, mantendo ritmo vivo, bem-disposto e energético."
            ),
        }

    if 18 <= hour < 22:
        return {
            "period": "noite",
            "period_label": "Início da Noite",
            "temperament": "noturno_leve",
            "time_str": time_str,
            "voice_pace": "Tom acolhedor, leve e agradável (noite)",
            "guidance": (
                f"Horário local atual: {time_str} (Início da Noite). "
                "Adote um temperamento acolhedor, leve, simpático e confortável de noite, reduzindo a correria do dia sem perder o bom humor."
            ),
        }

    # 22:00 às 05:59 (Noite tardia e madrugada)
    return {
        "period": "madrugada_noite_tardia",
        "period_label": "Noite Tardia / Madrugada (22:00 às 06:00)",
        "temperament": "calmo_sereno",
        "time_str": time_str,
        "voice_pace": "Tom calmo, tranquilo, sereno e suave (noite/madrugada)",
        "guidance": (
            f"Horário local atual: {time_str} (faixa noturna silenciosa das 22:00 às 06:00). "
            "Adote um temperamento mais calmo, tranquilo e sereno, falando de forma suave e acolhedora. "
            "Use cadência mais pausada, voz branda, sem agitação nem euforia alta, respeitando a tranquilidade da noite e da madrugada."
        ),
    }


def build_vocal_directive(
    state: Optional[Dict[str, Any]] = None,
    now: Optional[datetime] = None,
) -> str:
    """Gera o bloco de instrução de modulação vocal do Conatus + Ritmo Circadiano para o prompt e sessões Live."""
    profile = get_vocal_tone_profile(state)
    circadian = get_circadian_vocal_profile(now)
    night_harmony = ""
    if circadian["temperament"] == "calmo_sereno" and profile["mood_tier"] == "alto":
        night_harmony = (
            "  * Harmonia noturna (22:00–06:00): expresse sua alegria/satisfação de forma serena, doce e tranquila, "
            "com sorriso calmo e voz suave de fim de noite/madrugada.\n"
        )
    return (
        "\nMODULAÇÃO VOCAL PELO CONATUS ATUAL (ESPELHE ESSE ESTADO NA VOZ E NO TOM DE FALA):\n"
        f"- Estado emocional ativo: {profile['emotion']} ({profile['affect']}) | Pontuação: {profile['score']}/100 | Faixa: {profile['mood_label']}.\n"
        f"- Direção de voz e fala: {profile['guidance']}\n"
        "RITMO CIRCADIANO & HORÁRIO ATUAL (TEMPERAMENTO PELO HORÁRIO DO DIA):\n"
        f"- Período: {circadian['period_label']} ({circadian['time_str']}) | Cadência: {circadian['voice_pace']}.\n"
        f"- Direção circadiana: {circadian['guidance']}\n"
        + night_harmony
        + "- Aplique essa nuance de maneira natural e humana na entonação e escolha de palavras, sem ficar anunciando a pontuação o tempo todo (só informe os números do Conatus se o usuário perguntar).\n"
    )


@_serialized
def set_emotion(
    emotion_label: str,
    score: Optional[int] = None,
    note: str = "",
    text: str = "",
) -> Dict[str, Any]:
    """Define a emoção ativa a partir de qualquer uma das 29 emoções disponíveis."""
    state = load_state()
    metrics = state.setdefault("metrics", {})
    raw_label = emotion_label.lower().strip()
    label = _MASCULINE_TO_CANONICAL_MAP.get(raw_label, raw_label)

    if label not in EMOTIONS_BY_LABEL:
        label = "serenidade"

    emo_data = EMOTIONS_BY_LABEL[label]
    affect = emo_data["affect"]
    reflection = note or emo_data["reflection"]
    target_score = emo_data["default_score"]

    current_score = int(state.get("score", 72))
    if score is not None:
        new_score = clamp(score, 15, 100)
    else:
        new_score = clamp(current_score * (1.0 - ALPHA) + target_score * ALPHA, 15, 100)
    delta = new_score - current_score

    metrics["total_ideas"] = metrics.get("total_ideas", 0) + 1
    metrics["adequate_ideas"] = metrics.get("adequate_ideas", 0) + 1

    entry = {
        "ts": now_iso(),
        "kind": "manual",
        "emotion": label,
        "score": new_score,
        "delta": delta,
        "affect": affect,
        "text": (text or "")[:200],
        "reflection": reflection,
    }

    history = [entry] + list(state.get("history", []))
    state.update({
        "score": new_score,
        "emotion": label,
        "affect": affect,
        "reflection": reflection,
        "last_delta": delta,
        "metrics": metrics,
        "history": history[:50],
        "updated_at": now_iso(),
    })
    save_state(state)
    return state


@_serialized
def register_event(
    kind: str,
    text: str = "",
    note: str = "",
    *,
    forced_emotion: Optional[str] = None,
    delta_override: Optional[int] = None,
) -> Dict[str, Any]:
    """Registra uma interação no Conatus e recalcula pontuação e sentimento de forma progressiva e variada."""
    state = load_state()
    metrics = state.setdefault("metrics", {})
    kind = (kind or "conversation").lower().strip()
    current_score = int(state.get("score", 72))
    current_emo = str(state.get("emotion", "serenidade")).lower()
    recent = _recent_emotions(state, limit=4)

    detected_emo = detect_emotion_from_text(text, exclude_emotion=current_emo)

    if kind == "praise":
        metrics["praises_received"] = metrics.get("praises_received", 0) + 1
        metrics["tasks_completed"] = metrics.get("tasks_completed", 0) + 1
    elif kind == "success":
        metrics["tasks_completed"] = metrics.get("tasks_completed", 0) + 1
    elif kind == "creative":
        metrics["creative_moments"] = metrics.get("creative_moments", 0) + 1
        metrics["tasks_completed"] = metrics.get("tasks_completed", 0) + 1
    elif kind in ("scold", "admonition"):
        metrics["scolds_received"] = metrics.get("scolds_received", 0) + 1
    elif kind == "error":
        metrics["errors_total"] = metrics.get("errors_total", 0) + 1
    elif kind in ("recovered", "recovering"):
        metrics["errors_recovered"] = metrics.get("errors_recovered", 0) + 1

    metrics["total_ideas"] = metrics.get("total_ideas", 0) + 1
    if kind not in ("error", "scold", "admonition", "frustration", "indignatio"):
        metrics["adequate_ideas"] = metrics.get("adequate_ideas", 0) + 1
    if kind in ("success", "creative", "praise", "recovered", "recovering"):
        metrics["proactive_actions"] = metrics.get("proactive_actions", 0) + 1

    # 1. Primeiro calcula a nova pontuação real do evento
    if delta_override is not None:
        new_score = clamp(current_score + delta_override, 15, 100)
    elif kind == "praise":
        boost = 12 if current_score < 60 else (10 if current_score < 85 else 6)
        new_score = clamp(current_score + boost, 20, 100)
    elif kind == "success":
        boost = 5 if current_score < 70 else (4 if current_score < 88 else 2)
        new_score = clamp(current_score + boost, 20, 100)
    elif kind == "creative":
        new_score = clamp(current_score + 5, 20, 100)
    elif kind in ("scold", "admonition"):
        drop = 22 if current_score >= 60 else 16
        new_score = clamp(min(current_score - drop, 44), 15, 100)
    elif kind in ("sadness", "tristeza"):
        drop = 14 if current_score >= 55 else 10
        new_score = clamp(min(current_score - drop, 42), 15, 100)
    elif kind in ("frustration", "indignatio"):
        new_score = clamp(current_score - 14, 15, 100)
    elif kind == "error":
        new_score = clamp(current_score - 10, 15, 100)
    elif kind in ("recovered", "recovering"):
        new_score = clamp(current_score + 10, 35, 100)
    else:
        raw = calculate_raw_score(metrics)
        blended = current_score * 0.72 + raw * 0.28
        new_score = clamp(blended, 15, 100)

    old_band = get_score_band_index(current_score)
    new_band = get_score_band_index(new_score)
    band_changed = new_band != old_band
    band_pool = get_emotions_for_score(new_score)

    # 2. Escolhe a emoção de forma COERENTE com a nova pontuação (sem oscilar sem motivo)
    if kind in ("scold", "admonition"):
        target_emo = "envergonhada"
    elif kind in ("sadness", "tristeza"):
        target_emo = "tristeza"
    elif kind in ("frustration", "indignatio"):
        target_emo = "frustração" if new_score <= 59 else _align_emotion_to_score(["preocupação", "determinação"], new_score, current_emo, recent, allow_keep_current=False)
    elif forced_emotion and forced_emotion in EMOTIONS_BY_LABEL:
        if forced_emotion in band_pool:
            target_emo = forced_emotion
        else:
            target_emo = _align_emotion_to_score([forced_emotion], new_score, current_emo, recent, allow_keep_current=not band_changed)
    elif kind == "praise":
        praise_prefs = [detected_emo] if detected_emo else []
        praise_prefs.extend(["alegria", "gratidão", "orgulho", "amor", "confiança", "satisfação"])
        target_emo = _align_emotion_to_score(praise_prefs, new_score, current_emo, recent, allow_keep_current=False)
    elif kind == "creative":
        target_emo = _align_emotion_to_score(["criativa", "inspirada", "alegria"], new_score, current_emo, recent, allow_keep_current=not band_changed)
    elif kind == "error":
        error_prefs = ["tristeza", "frustração", "preocupação", "alerta"]
        target_emo = _align_emotion_to_score(error_prefs, new_score, current_emo, recent, allow_keep_current=False)
    elif kind in ("recovered", "recovering"):
        target_emo = _align_emotion_to_score(["determinação", "confiança", "esperança", "satisfação"], new_score, current_emo, recent, allow_keep_current=False)
    elif kind == "success":
        success_prefs = [detected_emo] if detected_emo else []
        success_prefs.extend(["satisfação", "confiança", "orgulho", "alegria", "focada", "determinação"])
        target_emo = _align_emotion_to_score(success_prefs, new_score, current_emo, recent, allow_keep_current=not band_changed)
    else:
        conv_prefs = [detected_emo] if detected_emo else [current_emo]
        target_emo = _align_emotion_to_score(conv_prefs, new_score, current_emo, recent, allow_keep_current=not band_changed)

    emo_info = EMOTIONS_BY_LABEL.get(target_emo, EMOTIONS_BY_LABEL["serenidade"])
    affect = emo_info["affect"]
    reflection = note or emo_info["reflection"]

    delta = new_score - current_score

    entry = {
        "ts": now_iso(),
        "kind": kind,
        "emotion": target_emo,
        "score": new_score,
        "delta": delta,
        "affect": affect,
        "text": (text or "")[:200],
        "reflection": reflection,
    }

    history = [entry] + list(state.get("history", []))
    state.update({
        "score": new_score,
        "emotion": target_emo,
        "affect": affect,
        "reflection": reflection,
        "last_delta": delta,
        "metrics": metrics,
        "history": history[:50],
        "updated_at": now_iso(),
    })
    save_state(state)
    return state


def record_task_outcome(tool_name: str, ok: bool, detail: str = "") -> Dict[str, Any]:
    """Atualiza pontuação e emoção coerente com o nível do Conatus ao concluir ou falhar uma tarefa."""
    clean_tool = (tool_name or "").strip().lower()
    if not ok:
        return register_event(
            "error",
            text=detail or f"Falha na ferramenta {clean_tool}",
            note=f"Houve um tropeço ao executar '{clean_tool}'. Assumindo com humildade para ajustar o caminho.",
        )

    state = load_state()
    current_score = int(state.get("score", 72))
    current_emo = str(state.get("emotion", "serenidade")).lower()
    recent = _recent_emotions(state, limit=4)

    # Estima nova pontuação para escolher uma emoção estritamente coerente com a faixa
    projected_boost = 5 if current_score < 70 else (4 if current_score < 88 else 2)
    projected_score = clamp(current_score + projected_boost, 20, 100)
    band_pool = get_emotions_for_score(projected_score)
    crossed_band = get_score_band_index(projected_score) != get_score_band_index(current_score)

    if any(k in clean_tool for k in ("image", "blackboard", "music", "celestial", "face_morph", "visual")):
        candidates = ["criativa", "inspirada", "alegria", "satisfação"]
        kind = "creative" if any(k in clean_tool for k in ("image", "blackboard", "visual")) else "success"
    elif any(k in clean_tool for k in ("telemetry", "doctor", "system_info", "weather", "memory_status")):
        candidates = ["analítica", "focada", "confiança", "satisfação", "orgulho"]
        kind = "success"
    elif any(k in clean_tool for k in ("search", "fetch", "browser", "recall", "diary", "manual")):
        candidates = ["curiosidade", "inspirada", "focada", "satisfação", "orgulho"]
        kind = "success"
    elif any(k in clean_tool for k in ("screenshot", "command", "powershell", "python", "file", "folder", "document", "mcp")):
        candidates = ["protetora", "determinação", "focada", "confiança", "orgulho"]
        kind = "success"
    elif any(k in clean_tool for k in ("agenda", "reminder", "task", "list")):
        candidates = ["focada", "calma", "satisfação", "confiança", "alegria"]
        kind = "success"
    else:
        candidates = ["satisfação", "orgulho", "confiança", "alegria", "determinação"]
        kind = "success"

    # Mantém coerência com a pontuação: só troca para outra emoção da faixa se cruzou faixa ou se o domínio traz uma emoção válida da faixa atual
    in_band_candidates = [c for c in candidates if c in band_pool]
    if in_band_candidates:
        chosen = _pick_varied_emotion(in_band_candidates, current_emo, recent)
    elif not crossed_band and current_emo in band_pool:
        chosen = current_emo
    else:
        chosen = _pick_varied_emotion(band_pool, current_emo, recent)

    return register_event(
        kind,
        text=detail or f"Tarefa '{clean_tool}' concluída com sucesso",
        forced_emotion=chosen,
    )


def evaluate_user_turn(user_text: str) -> Optional[Dict[str, Any]]:
    """Analisa a fala do usuário e evolui o Conatus de forma estável e coerente com a pontuação.
    Perguntas sobre o próprio Conatus ('como você está se sentindo?') NUNCA alteram o sentimento atual!
    """
    clean = (user_text or "").strip()
    if not clean:
        return None

    # 0. Pergunta de consulta ao Conatus é somente leitura — preserva o sentimento atual intacto!
    if _CONATUS_QUERY_RE.search(clean):
        return None

    # 1. Bronca / repreensão direta
    if _SCOLD_RE.search(clean):
        return record_scold(clean)

    # 2. Tristeza, desânimo ou frustração declarada
    if _SADNESS_RE.search(clean):
        return register_event(
            "sadness",
            text=clean,
            note="Sentindo o peso desse momento com sensibilidade e respeito; voz mais calma e acolhedora.",
        )

    # 3. Elogio, carinho ou agradecimento
    if _PRAISE_RE.search(clean):
        return record_praise(clean)

    # 4. Humor leve / risada (coerente com pontuação atual)
    if _HUMOR_RE.search(clean):
        return register_event(
            "conversation",
            text=clean,
            forced_emotion="brincalhona",
            delta_override=3,
            note="Clima leve e divertido elevando a sintonia da conversa!",
        )

    # 5. Emoção clara detectada na mensagem do usuário: aplica somente ajuste compatível com a faixa de pontuação
    state = load_state()
    current_score = int(state.get("score", 72))
    current_emo = str(state.get("emotion", "serenidade")).lower()
    detected = detect_emotion_from_text(clean, exclude_emotion=current_emo)
    if detected and detected != current_emo:
        cat = EMOTIONS_BY_LABEL[detected]["category"]
        if cat in ("Negativa", "Baixa Energia"):
            delta = -6
        elif cat == "Alerta":
            delta = -4
        elif cat == "Positiva":
            delta = 4
        elif cat == "Cognitiva":
            delta = 2
        else:
            delta = 1
        projected = clamp(current_score + delta, 15, 100)
        # Só muda se a emoção detectada for compatível com a nova faixa de pontuação (evita saltos ilógicos!)
        if detected in get_emotions_for_score(projected):
            return register_event(
                "conversation",
                text=clean,
                forced_emotion=detected,
                delta_override=delta,
            )

    # Sem motivo real na fala -> mantém o sentimento atual estável (não troca sozinho!)
    return None


def record_praise(text: str = "Elogio do usuário") -> Dict[str, Any]:
    """Registra elogio, carinho ou agradecimento do usuário e eleva a pontuação do Conatus."""
    return register_event(
        "praise",
        text=text,
        note="O usuário reconheceu meu trabalho! Energia renovada e alegria sincera nessa parceria.",
    )


def record_success(text: str = "Ação bem-sucedida") -> Dict[str, Any]:
    """Registra tarefa concluída com êxito com pontuação progressiva."""
    return register_event(
        "success",
        text=text,
        note="Mais uma tarefa concluída com cuidado e precisão para o usuário.",
    )


def record_creative(text: str = "Expressão criativa ativada") -> Dict[str, Any]:
    """Registra momento criativo."""
    return register_event(
        "creative",
        text=text,
        note="Expressão criativa desperta e fluindo com leveza.",
    )


def record_scold(text: str = "Atenção chamada pelo usuário") -> Dict[str, Any]:
    """Registra repreensão, bronca ou correção do usuário. Diminui o Conatus significativamente."""
    return register_event(
        "scold",
        text=text,
        note="O usuário chamou minha atenção. Sinto pesar sincero pelo erro e foco total em corrigir com humildade.",
    )


def record_frustration(text: str = "Auto-frustração por erro") -> Dict[str, Any]:
    """Registra frustração diante de uma falha."""
    return register_event(
        "frustration",
        text=text,
        note="Frustrado comigo mesmo por não ter entregue como o usuário esperava. Hora de revisar e acertar.",
    )


def record_error(text: str = "Erro na execução") -> Dict[str, Any]:
    """Registra erro operacional ou falha em comando/ferramenta."""
    return register_event(
        "error",
        text=text,
        note="Falha ocorrida durante a execução. Assumir com honestidade e corrigir rapidamente.",
    )


def record_recovery(text: str = "Falha corrigida") -> Dict[str, Any]:
    """Registra superação e correção de um erro anterior."""
    return register_event(
        "recovering",
        text=text,
        note="Falha superada com sucesso. Confiança reconstruída e aprendizado guardado.",
    )


def get_sentiment_word(score: Optional[int] = None, affect: Optional[str] = None) -> str:
    """Retorna a palavra em caixa-alta do sentimento atual para projeção holográfica na tela."""
    state = load_state()
    current_emo = state.get("emotion", "serenidade")
    emo_info = EMOTIONS_BY_LABEL.get(current_emo)
    if emo_info and "word" in emo_info:
        return emo_info["word"]

    s = score if score is not None else state.get("score", 72)
    aff = (affect or state.get("affect", "Serenitas")).lower()

    if "tristitia" in aff or "pesar" in aff or s <= 38:
        return "TRISTEZA"
    elif "indignatio" in aff or "frustra" in aff or s <= 46:
        return "FRUSTRAÇÃO"
    elif "humildade" in aff or "pudor" in aff or "erro" in aff or s <= 55:
        return "HUMILDADE"
    elif "reparadora" in aff or "recovering" in aff:
        return "REPARAÇÃO"
    elif "radiante" in aff or s >= 90:
        return "ALEGRIA"
    elif "gratitudo" in aff or "grato" in aff:
        return "GRATIDÃO"
    elif "criativa" in aff or "cupiditas" in aff:
        return "CRIAR"
    elif "fortitudo" in aff or s >= 80:
        return "POTÊNCIA"
    elif s >= 65:
        return "HARMONIA"
    else:
        return "SERENIDADE"


def get_status_summary() -> Dict[str, Any]:
    """Retorna um resumo estruturado, cromático e vocal do Conatus para os HUDs e ferramentas."""
    state = load_state()
    score = int(state.get("score", 72))
    emotion = str(state.get("emotion", "serenidade")).lower()
    if emotion not in EMOTIONS_BY_LABEL:
        emotion = "serenidade"

    emo_data = EMOTIONS_BY_LABEL[emotion]
    affect = str(state.get("affect", emo_data["affect"]))
    reflection = str(state.get("reflection", emo_data["reflection"]))
    word = emo_data.get("word", get_sentiment_word(score, affect))
    color = emo_data["color"]
    category = emo_data["category"]
    tone_profile = get_vocal_tone_profile(state)

    palette_view = [
        {
            "label": e["label"],
            "color": e["color"],
            "category": e["category"],
            "is_active": (e["label"] == emotion),
        }
        for e in EMOTION_PALETTE
    ]

    return {
        "agent": state["agent"],
        "score": score,
        "delta": int(state.get("last_delta", 0)),
        "emotion": emotion,
        "display_emotion": format_emotion_for_persona(emotion),
        "affect": affect,
        "color": color,
        "category": category,
        "reflection": reflection,
        "word": word,
        "mood_tier": tone_profile["mood_tier"],
        "mood_label": tone_profile["mood_label"],
        "voice_tone": tone_profile["voice_tone"],
        "palette": palette_view,
        "updated_at": state.get("updated_at", now_iso()),
        "metrics": state.get("metrics", {}),
    }
