"""Consultas, fontes de notícias e controle de cota da pesquisa web."""

import datetime
from email.utils import parsedate_to_datetime
import html
import logging
import os
import re
import threading
import time
from typing import Any, Optional
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

logger = logging.getLogger("elo_tools")


def _create_ddgs_client():
    """Retorna cliente DDGS suportando tanto pacote 'ddgs' quanto 'duckduckgo_search'."""
    import warnings
    try:
        from ddgs import DDGS
        return DDGS()
    except Exception:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                from duckduckgo_search import DDGS
                return DDGS()
        except Exception:
            return None


_RECENCY_SEARCH_TERMS = (
    "notícia", "notícias", "noticia", "noticias", "news",
    "último", "última", "últimos", "últimas", "ultimo", "ultima", "ultimos", "ultimas",
    "mais recente", "recente", "recentes", "novo", "nova", "novos", "novas",
    "novidade", "novidades", "lançamento", "lançamentos", "lancamento", "lancamentos",
    "lançou", "lancou", "atualizado", "atualização", "atualizacao", "versão", "versao",
    "hoje", "agora", "release", "latest", "announced",
)

_TECH_GLOBAL_TERMS = (
    "gemini", "openai", "chatgpt", "gpt", "claude", "anthropic", "llama", "meta",
    "grok", "deepseek", "nvidia", "google", "microsoft", "apple", "android",
    "python", "llm", "ia", "ai", "modelo", "modelos", "chip", "gpu", "api",
    "software", "github", "argon", "carbon",
)

_OFFICIAL_TECH_DOMAINS = (
    "blog.google", "deepmind.google", "ai.google.dev", "developers.googleblog.com",
    "openai.com", "anthropic.com", "docs.python.org", "github.com",
    "learn.microsoft.com", "developer.apple.com", "reuters.com", "apnews.com",
    "bbc.com", "theverge.com", "techcrunch.com", "arstechnica.com",
)


def _sanitize_search_query(raw_query: str) -> str:
    """Remove ruído conversacional e data por extenso que derrubam buscadores."""
    q = (raw_query or "").strip()
    if not q:
        return ""
    months = "janeiro|fevereiro|março|marco|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro"
    q = re.sub(rf"\b(?:hoje|nesta\s+data|dia)\s+\d{{1,2}}\s+de\s+(?:{months})(?:\s+de\s+\d{{4}})?\b", " ", q, flags=re.IGNORECASE)
    q = re.sub(rf"\b\d{{1,2}}\s+de\s+(?:{months})(?:\s+de\s+\d{{4}})?\b", " ", q, flags=re.IGNORECASE)
    q = re.sub(r"\b(?:hoje|agora|recentemente|atualmente|por favor|me diga|quais são os|quais sao os|quais são|quais sao|últimas novidades|ultimas novidades)\b", " ", q, flags=re.IGNORECASE)
    q = re.sub(r"\s+", " ", q).strip(" ,.-?!")
    return q or raw_query.strip()


def _has_recency_intent(query: str) -> bool:
    q_low = (query or "").lower()
    return any(k in q_low for k in _RECENCY_SEARCH_TERMS) or q_low in (
        "ia", "ai", "inteligencia artificial", "inteligência artificial"
    )


def _build_english_companion_query(clean_query: str) -> str:
    """Gera consulta complementar curta em inglês para tópicos globais de IA/tech/lançamentos."""
    q_low = (clean_query or "").lower()
    if not any(t in q_low for t in _TECH_GLOBAL_TERMS):
        return ""
    if any(local_t in q_low for local_t in ("brasil", "prefeitura", "receita federal", "inss", "enem", "sus", "fipe")):
        return ""

    replacements = [
        (r"\bintelig[eê]ncia artificial\b", "AI"),
        (r"\bia\b", "AI"),
        (r"\b(?:mais recente|mais recentes|[uú]ltimo|[uú]ltima|[uú]ltimos|[uú]ltimas|novo|nova|novos|novas)\b", "latest"),
        (r"\b(?:lan[cç]amento|lan[cç]amentos|lan[cç]ou|novidade|novidades)\b", "release"),
        (r"\bmodelos?\b", "model"),
        (r"\bvers[aã]o\b", "version"),
        (r"\bnot[ií]cias?\b", "news"),
        (r"\bap[oó]s\b", ""),
        (r"\b(?:do|da|dos|das|de|em|na|no|para|com|que|qual|quais)\b", " "),
    ]
    en = clean_query
    for pattern, repl in replacements:
        en = re.sub(pattern, repl, en, flags=re.IGNORECASE)
    tokens: list[str] = []
    seen_tok: set[str] = set()
    for tok in en.split():
        low = tok.lower()
        if low in seen_tok:
            continue
        seen_tok.add(low)
        tokens.append(tok)
    en_clean = " ".join(tokens[:7]).strip()
    if not en_clean or en_clean.lower() == clean_query.lower():
        return ""
    return en_clean


def _parse_search_timestamp(raw_date: str) -> float:
    val = (raw_date or "").strip()
    if not val or val.lower() == "hoje":
        return 0.0
    try:
        iso = val.replace("Z", "+00:00")
        dt = datetime.datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        return dt.timestamp()
    except Exception:
        pass
    for fmt in ("%d/%m/%Y às %H:%M", "%d/%m/%Y %H:%M", "%d/%m/%Y"):
        try:
            dt = datetime.datetime.strptime(val, fmt).replace(tzinfo=datetime.timezone.utc)
            return dt.timestamp()
        except Exception:
            continue
    return 0.0


def _ddgs_text_safe(ddgs: Any, query: str, region: str = "br-pt", timelimit: Optional[str] = None, max_results: int = 5) -> list[dict[str, str]]:
    if ddgs is None or not query:
        return []
    attempts: list[dict[str, Any]] = []
    if timelimit:
        attempts.append({"region": region, "timelimit": timelimit, "max_results": max_results})
    attempts.append({"region": region, "max_results": max_results})
    attempts.append({"max_results": max_results})

    raw_rows: list[Any] = []
    for kw in attempts:
        try:
            raw_rows = list(ddgs.text(query, **kw) or [])
            if raw_rows:
                break
        except TypeError:
            continue
        except Exception:
            continue

    items: list[dict[str, Any]] = []
    for r in raw_rows:
        if not isinstance(r, dict):
            continue
        title = (r.get("title") or "").strip()
        link = (r.get("href") or r.get("link") or "").strip()
        snippet = (r.get("body") or r.get("snippet") or "").strip()
        if title or snippet or link:
            items.append({
                "title": title or "Sem título",
                "link": link,
                "snippet": snippet,
                "source_type": "ddgs_text",
                "published_ts": 0.0,
            })
    return items


def _ddgs_news_safe(ddgs: Any, query: str, region: str = "br-pt", timelimit: Optional[str] = "m", max_results: int = 5) -> list[dict[str, Any]]:
    if ddgs is None or not query or not hasattr(ddgs, "news"):
        return []
    attempts: list[dict[str, Any]] = []
    if timelimit:
        attempts.append({"region": region, "timelimit": timelimit, "max_results": max_results})
    attempts.append({"region": region, "max_results": max_results})
    attempts.append({"max_results": max_results})

    raw_rows: list[Any] = []
    for kw in attempts:
        try:
            raw_rows = list(ddgs.news(query, **kw) or [])
            if raw_rows:
                break
        except TypeError:
            continue
        except Exception:
            continue

    items: list[dict[str, Any]] = []
    for r in raw_rows:
        if not isinstance(r, dict):
            continue
        title = (r.get("title") or "").strip()
        link = (r.get("url") or r.get("href") or "").strip()
        snippet = (r.get("body") or r.get("snippet") or "").strip()
        date_raw = (r.get("date") or "").strip()
        ts = _parse_search_timestamp(date_raw)
        date_label = ""
        if ts > 0:
            date_label = datetime.datetime.fromtimestamp(ts, tz=datetime.timezone.utc).strftime("%d/%m/%Y")
        source_name = (r.get("source") or "").strip()
        if title or snippet or link:
            items.append({
                "title": f"[{source_name}] {title}" if source_name and not title.startswith("[") else (title or "Notícia Web"),
                "link": link,
                "snippet": snippet,
                "date": date_label,
                "published_ts": ts,
                "source_type": "ddgs_news",
            })
    return items


_GROUNDING_COOLDOWN_SEC = 45.0
_grounding_cooldown_lock = threading.Lock()
_grounding_cooldown_until = 0.0


def _reset_grounding_cooldown() -> None:
    """Reseta cooldown de cota (429) do Google Search Grounding (usado em testes)."""
    global _grounding_cooldown_until
    with _grounding_cooldown_lock:
        _grounding_cooldown_until = 0.0


def _google_search_grounding(query: str, max_sources: int = 4) -> Optional[dict[str, Any]]:
    """Camada B híbrida: usa Google Search Grounding nativo via Gemini API com fallback de modelo e failover de chave."""
    global _grounding_cooldown_until
    clean_q = (query or "").strip()
    if not clean_q:
        return None
    with _grounding_cooldown_lock:
        if time.monotonic() < _grounding_cooldown_until:
            return None
    try:
        import elo_config
        _, active_key = elo_config.get_active_api_key()
        initial_key = (
            active_key
            or os.environ.get("ELO_GOOGLE_API_KEY")
            or os.environ.get("GEMINI_API_KEY")
            or os.environ.get("GOOGLE_API_KEY")
            or ""
        ).strip()
        if not initial_key:
            return None

        from google import genai
        from google.genai import types

        from gemini_models import text_model_chain
        candidate_models = text_model_chain(os.environ.get("ELO_GEMINI_GROUNDING_MODEL")
                                            or os.environ.get("ELO_GEMINI_TEXT_MODEL"))

        prompt = (
            f"Pesquise na web via Google Search a informação mais recente e confirmada sobre: {clean_q}. "
            "Responda em português de forma objetiva (3 a 6 linhas), citando versões/modelos exatos e datas reais."
        )

        seen_keys: set[str] = set()
        current_key = initial_key
        saw_rate_limit = False

        while current_key and current_key not in seen_keys and len(seen_keys) < 4:
            seen_keys.add(current_key)
            client = genai.Client(http_options={"api_version": "v1beta"}, api_key=current_key)
            key_failure_code = ""

            for model in candidate_models:
                try:
                    resp = client.models.generate_content(
                        model=model,
                        contents=prompt,
                        config=types.GenerateContentConfig(
                            tools=[types.Tool(google_search=types.GoogleSearch())],
                            temperature=0.1,
                        ),
                    )
                    summary = (getattr(resp, "text", None) or "").strip()
                    sources: list[dict[str, Any]] = []
                    candidates = getattr(resp, "candidates", None) or []
                    if candidates:
                        meta = getattr(candidates[0], "grounding_metadata", None)
                        chunks = getattr(meta, "grounding_chunks", None) or []
                        for ch in chunks:
                            web = getattr(ch, "web", None)
                            uri = (getattr(web, "uri", None) or "").strip() if web else ""
                            title = (getattr(web, "title", None) or "").strip() if web else ""
                            if not uri:
                                continue
                            domain = ""
                            if "." in title and " " not in title and "/" not in title:
                                domain = title.replace("www.", "")
                            else:
                                try:
                                    domain = urllib.parse.urlparse(uri).netloc.replace("www.", "")
                                except Exception:
                                    domain = "google"
                            sources.append({
                                "title": title or domain or "Fonte Google Search",
                                "link": uri,
                                "snippet": summary[:220] if summary else "Fonte verificada via Google Search.",
                                "domain": domain or "google",
                                "source_type": "google_grounding",
                                "published_ts": time.time(),
                                "date": datetime.datetime.now().strftime("%d/%m/%Y"),
                            })
                            if len(sources) >= max_sources:
                                break

                    if summary or sources:
                        with _grounding_cooldown_lock:
                            _grounding_cooldown_until = 0.0
                        return {"summary": summary, "sources": sources}
                except Exception as exc:
                    err_low = str(exc or "").lower()
                    code = ""
                    try:
                        code, _, _ = elo_config.classify_provider_error(exc, context="text")
                    except Exception:
                        pass
                    if code == "rate_limit" or "429" in err_low or "resource_exhausted" in err_low or "quota" in err_low:
                        saw_rate_limit = True
                        key_failure_code = "rate_limit"
                        continue
                    if code == "invalid_api_key" or "api_key_invalid" in err_low or "401" in err_low or "403" in err_low:
                        key_failure_code = "invalid_api_key"
                        break
                    if "404" in err_low or "not_found" in err_low or "no longer available" in err_low:
                        continue
                    # Outro erro transitório no modelo atual: tenta próximo modelo candidato
                    continue

            if key_failure_code in ("rate_limit", "invalid_api_key"):
                try:
                    nxt = elo_config.failover_to_next_api_key(current_key, reason_code=key_failure_code)
                except Exception:
                    nxt = None
                if nxt and nxt.get("key") and nxt["key"] not in seen_keys:
                    current_key = str(nxt["key"]).strip()
                    continue
            break

        if saw_rate_limit:
            with _grounding_cooldown_lock:
                _grounding_cooldown_until = time.monotonic() + _GROUNDING_COOLDOWN_SEC
            logger.warning(
                "[search_web] Google Search Grounding atingiu limite de cota (429); usando fallback gratuito por %.0fs.",
                _GROUNDING_COOLDOWN_SEC,
            )
        return None
    except Exception:
        return None


def _fetch_bing_news_rss(query: str, max_items: int = 6) -> list[dict[str, str]]:
    """Consulta notícias em tempo real pelo Bing News RSS oficial com extração de resumos ricos e URLs diretas."""
    clean_query = (query or "").strip()
    if not clean_query:
        clean_query = "inteligência artificial"

    b_url = f"https://www.bing.com/news/search?q={urllib.parse.quote(clean_query)}&format=rss"
    req = urllib.request.Request(
        b_url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        }
    )

    news_items: list[dict[str, str]] = []
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            xml_data = resp.read()

        root = ET.fromstring(xml_data)
        items = root.findall(".//item")
        for it in items[:max_items]:
            raw_title = (it.findtext("title") or "").strip()
            raw_desc = (it.findtext("description") or "").strip()
            raw_link = (it.findtext("link") or "").strip()
            pub_date = (it.findtext("pubDate") or "").strip()

            clean_title = re.sub(r'<[^>]+>', '', raw_title).strip()
            clean_snippet = re.sub(r'<[^>]+>', ' ', raw_desc)
            clean_snippet = html.unescape(clean_snippet)
            clean_snippet = re.sub(r'\s+', ' ', clean_snippet).strip()

            # Extrai URL de destino real caso venha empacotada no redirecionador Bing
            dest_url = raw_link
            try:
                p = urllib.parse.urlparse(raw_link)
                qs = urllib.parse.parse_qs(p.query)
                if "url" in qs and qs["url"]:
                    dest_url = qs["url"][0]
            except Exception:
                pass

            # Extrai veículo/domínio da notícia
            source = "Imprensa Web"
            try:
                p_dest = urllib.parse.urlparse(dest_url)
                host = p_dest.netloc.replace("www.", "")
                if host:
                    source = host
            except Exception:
                pass

            date_str = "Hoje"
            published_ts = 0.0
            if pub_date:
                try:
                    dt = parsedate_to_datetime(pub_date)
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=datetime.timezone.utc)
                    published_ts = dt.timestamp()
                    date_str = dt.strftime("%d/%m/%Y às %H:%M")
                except Exception:
                    date_str = pub_date[:16]

            # Enclosure de imagem se fornecido no feed
            image_url = ""
            for ch in it:
                tag_local = ch.tag.split("}")[-1].lower()
                if tag_local == "image" and ch.text and ch.text.strip():
                    img_candidate = ch.text.strip().replace("http://", "https://")
                    if img_candidate.startswith("https://"):
                        image_url = img_candidate
                        break
            enc = it.find("enclosure")
            if enc is not None:
                e_url = enc.attrib.get("url", "")
                e_type = enc.attrib.get("type", "")
                if e_type.startswith("image/") or any(ext in e_url.lower() for ext in [".jpg", ".jpeg", ".png", ".webp"]):
                    image_url = e_url
            if not image_url and raw_desc:
                img_m = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', raw_desc, re.I)
                if img_m:
                    image_url = img_m.group(1).replace("http://", "https://")

            if clean_title:
                news_items.append({
                    "title": clean_title,
                    "body": clean_snippet or clean_title,
                    "url": dest_url,
                    "source": source,
                    "date": date_str,
                    "published_ts": published_ts,
                    "image": image_url,
                })
    except Exception as exc:
        pass

    return news_items


def _fetch_google_news_rss(query: str, max_items: int = 6, lang: str = "auto") -> list[dict[str, Any]]:
    """Consulta notícias em tempo real pelo Google News RSS oficial de alta velocidade."""
    clean_query = (query or "").strip()
    if not clean_query:
        clean_query = "inteligência artificial"

    news_items: list[dict[str, Any]] = []
    q_lower = clean_query.lower()
    if lang == "en":
        is_en = True
    elif lang == "pt":
        is_en = False
    else:
        is_en = any(w in q_lower.split() for w in ["ai", "news", "tech", "artificial", "intelligence", "world", "latest", "release", "model"]) and not any(w in q_lower for w in ["notícia", "notícias", "inteligência", "brasil", "hoje", "lançamento"])

    if is_en:
        rss_url = f"https://news.google.com/rss/search?q={urllib.parse.quote(clean_query)}&hl=en-US&gl=US&ceid=US:en"
    else:
        q_term = clean_query
        if q_term in ("ia", "ai", "inteligencia artificial", "inteligência artificial"):
            q_term = "inteligência artificial OR IA"
        rss_url = f"https://news.google.com/rss/search?q={urllib.parse.quote(q_term)}&hl=pt-BR&gl=BR&ceid=BR:pt-419"

    try:
        req = urllib.request.Request(
            rss_url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
            }
        )
        with urllib.request.urlopen(req, timeout=6) as resp:
            xml_data = resp.read()

        root = ET.fromstring(xml_data)
        items = root.findall(".//item")
        for it in items[:max_items]:
            raw_title = (it.findtext("title") or "").strip()
            source = (it.findtext("source") or "").strip()
            pub_date = (it.findtext("pubDate") or "").strip()
            link = (it.findtext("link") or "").strip()
            raw_desc = (it.findtext("description") or "").strip()

            clean_title = re.sub(r'<[^>]+>', '', raw_title).strip()
            if " - " in clean_title:
                parts = clean_title.rsplit(" - ", 1)
                clean_title = parts[0].strip()
                if not source:
                    source = parts[1].strip()
            if not source:
                source = "Imprensa Web"

            clean_snippet = re.sub(r'<[^>]+>', ' ', raw_desc)
            clean_snippet = html.unescape(clean_snippet)
            clean_snippet = re.sub(r'\s+', ' ', clean_snippet).strip()
            clean_snippet = clean_snippet.replace(f"&nbsp;&nbsp;{source}", "").replace(source, "").strip()

            date_str = "Hoje"
            published_ts = 0.0
            if pub_date:
                try:
                    dt = parsedate_to_datetime(pub_date)
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=datetime.timezone.utc)
                    published_ts = dt.timestamp()
                    date_str = dt.strftime("%d/%m/%Y às %H:%M")
                except Exception:
                    date_str = pub_date[:16]

            if clean_title:
                news_items.append({
                    "title": clean_title,
                    "body": clean_snippet or clean_title,
                    "url": link,
                    "source": source,
                    "date": date_str,
                    "published_ts": published_ts,
                    "image": "",
                })
    except Exception as exc:
        logger.warning("[news_engine] Consulta Google News RSS indisponível.")

    return news_items
