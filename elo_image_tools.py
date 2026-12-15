"""Coleta, validação e classificação de imagens para projeção."""

import io
import json
import logging
import re
from typing import Any, Optional
import urllib.parse
import urllib.request

logger = logging.getLogger("elo_tools")


_IMAGE_HTTP_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

_SPACE_NOISE_WORDS = (
    "child", "children", "kid", "kids", "student", "students", "classroom",
    "school", "teacher", "outreach", "booth", "conference", "ceremony", "award",
    "audience", "crowd", "panel", "speaker", "visitor", "exhibit", "meeting",
    "selfie", "girl", "boy", "group photo", "celebration", "anniversary",
    "museum", "tour", "employee", "staff", "crew", "volunteer", "intern",
    "interns", "briefing", "press", "signing", "stage", "cake", "poster",
    "flyer", "badge", "patch", "logo", "infographic", "bruno mars", "candy",
)

_PEOPLE_QUERY_HINTS = (
    "astronaut", "astronauta", "pessoa", "pessoas", "people", "crianca", "criança",
    "child", "children", "student", "estudante", "homem", "mulher", "retrato",
    "portrait", "equipe", "team", "cientista", "cosmonauta",
)

_IMAGE_MAGIC_SIGNATURES = (
    b"\xff\xd8\xff",       # JPEG
    b"\x89PNG\r\n\x1a\n",  # PNG
    b"GIF87a",
    b"GIF89a",
)


def _is_bad_image_url(url: str) -> bool:
    low = str(url or "").lower().split("?", 1)[0]
    if not low.startswith(("http://", "https://")):
        return True
    return any(low.endswith(ext) for ext in (".svg", ".ico", ".gif")) or any(
        tok in low for tok in ("favicon", "spacer.png", "1x1.", "pixel.", "badge-logo")
    )


def _query_requests_people(query_low: str) -> bool:
    return any(tok in query_low for tok in _PEOPLE_QUERY_HINTS)


def _score_nasa_item(
    it_data: dict[str, Any],
    matched_space_term: str,
    clean_query: str,
    people_requested: bool,
) -> int:
    """Pontua candidato da NASA por título/descrição/keywords, barrando eventos e fotos fora de contexto."""
    title = str(it_data.get("title") or "").strip()
    desc = str(it_data.get("description") or "").strip()
    keywords = " ".join(str(k) for k in (it_data.get("keywords") or []) if k)
    center = str(it_data.get("center") or "").strip().lower()

    title_low = title.lower()
    full_low = f"{title_low} {desc.lower()} {keywords.lower()}"
    target_tokens = [t.lower() for t in re.findall(r"[a-zA-Z0-9]+", matched_space_term) if len(t) > 1]

    score = 105
    if matched_space_term.lower() in title_low:
        score += 45
    score += sum(20 for tok in target_tokens if tok in full_low)

    for cue in ("planet", "globe", "surface", "mosaic", "orbiter", "rover", "hubble", "webb", "jwst", "nebula", "galaxy", "telescope", "hemisphere"):
        if cue in full_low:
            score += 22
    if center in ("jpl", "gsfc", "stsci"):
        score += 24
    elif center in ("hq", "nhq") and not people_requested:
        score -= 190

    if not people_requested:
        for noise in _SPACE_NOISE_WORDS:
            if re.search(rf"\b{re.escape(noise)}\b", full_low):
                score -= 220
                break
        if any(w in title_low for w in ("event", "visit", "briefing", "press conference", "interns", "celebration", "ceremony")):
            score -= 150
    return score


def _collect_wikipedia_candidates(
    lang: str,
    clean_query: str,
    subject_tokens: list[str],
    numeric_tokens: list[str],
    lang_bonus: int = 0,
) -> list[dict[str, Any]]:
    """Consulta PageImages na Wikipédia (PT/EN) aplicando validação estrita de título e tokens."""
    found: list[dict[str, Any]] = []
    wiki_url = (
        f"https://{lang}.wikipedia.org/w/api.php?action=query&generator=search"
        f"&gsrsearch={urllib.parse.quote(clean_query)}&gsrlimit=5&prop=pageimages"
        f"&piprop=original|thumbnail&pithumbsize=960&format=json"
    )
    w_req = urllib.request.Request(wiki_url, headers={"User-Agent": "EloNeuralDesktop/2.5 (https://eloneural.com)"})
    with urllib.request.urlopen(w_req, timeout=2.2) as resp:
        wdata = json.loads(resp.read().decode("utf-8", errors="replace"))
        pages = wdata.get("query", {}).get("pages", {})
        essential_tokens = [t for t in subject_tokens if t not in {"modelo", "design", "versao", "versão", "laptop", "planeta"}]
        if not essential_tokens:
            essential_tokens = subject_tokens
        for _, pval in pages.items():
            p_title = pval.get("title", "")
            p_lower = p_title.lower()
            p_no_parens = re.sub(r"\([^)]*\)", "", p_lower).strip()
            p_tokens = [t.lower() for t in re.findall(r"[a-zA-Z0-9áéíóúâêîôûãõç]+", p_no_parens) if len(t) > 1]

            if numeric_tokens and not all(num in p_lower for num in numeric_tokens):
                continue

            matches = sum(1 for st in essential_tokens if st in p_lower)
            match_ratio = matches / len(essential_tokens) if essential_tokens else 0
            if match_ratio < 0.8:
                continue

            extra_tokens = [t for t in p_tokens if t not in essential_tokens and t not in {"de", "da", "do", "das", "dos", "em", "na", "no", "of", "the", "in"}]
            penalty = len(extra_tokens) * 28

            orig = pval.get("original", {}).get("source")
            thumb = pval.get("thumbnail", {}).get("source")
            img_url = thumb or orig
            if img_url and not _is_bad_image_url(img_url):
                score = 125 + lang_bonus + int(match_ratio * 45) - penalty
                if p_no_parens == clean_query.lower().strip():
                    score += 55
                if any(myth in p_lower for myth in ("(mitologia", "(mythology", "(desambiguação", "(disambiguation", "(banda", "(filme", "(álbum", "(música")):
                    score -= 180
                found.append({
                    "score": score,
                    "image_url": img_url,
                    "thumbnail": thumb or img_url,
                    "title": p_title,
                    "source": f"Wikipédia ({lang.upper()})",
                    "url": f"https://{lang}.wikipedia.org/wiki/{urllib.parse.quote(p_title)}",
                })
    return found


_CANONICAL_WIKI_SLUGS = {
    "Earth": ("Earth", "Terra_(planeta)"),
    "Mars": ("Mars", "Marte_(planeta)"),
    "Moon": ("Moon", "Lua"),
    "Sun": ("Sun", "Sol"),
    "Saturn": ("Saturn", "Saturno_(planeta)"),
    "Jupiter": ("Jupiter", "Júpiter_(planeta)"),
    "Uranus": ("Uranus", "Urano_(planeta)"),
    "Neptune": ("Neptune", "Netuno_(planeta)"),
    "Pluto": ("Pluto", "Plutão"),
    "Venus": ("Venus", "Vénus_(planeta)"),
    "Mercury": ("Mercury_(planet)", "Mercúrio_(planeta)"),
    "Solar System": ("Solar_System", "Sistema_Solar"),
    "Milky Way": ("Milky_Way", "Via_Láctea"),
    "Black Hole": ("Black_hole", "Buraco_negro"),
    "Galaxy": ("Galaxy", "Galáxia"),
    "Nebula": ("Nebula", "Nebulosa"),
    "James Webb Space Telescope": ("James_Webb_Space_Telescope", "Telescópio_Espacial_James_Webb"),
    "Hubble Space Telescope": ("Hubble_Space_Telescope", "Telescópio_Espacial_Hubble"),
    "International Space Station": ("International_Space_Station", "Estação_Espacial_Internacional"),
}


def _collect_canonical_wiki_summary(matched_space_term: str, clean_query: str) -> list[dict[str, Any]]:
    """Busca instantaneamente (~0.2s) a imagem enciclopédica principal via REST Summary da Wikipédia."""
    slugs = _CANONICAL_WIKI_SLUGS.get(matched_space_term)
    if not slugs:
        return []
    en_slug, pt_slug = slugs
    out: list[dict[str, Any]] = []
    for lang, slug, bonus in (("pt", pt_slug, 20), ("en", en_slug, 15)):
        try:
            url = f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(slug, safe='()_')}"
            req = urllib.request.Request(url, headers={"User-Agent": "EloNeuralDesktop/2.5 (https://eloneural.com)"})
            with urllib.request.urlopen(req, timeout=1.8) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            thumb = (data.get("thumbnail") or {}).get("source") or ""
            orig = (data.get("originalimage") or {}).get("source") or ""
            if thumb and re.search(r"/\d+px-", thumb):
                thumb = re.sub(r"/\d+px-", "/960px-", thumb, count=1)
            img_url = thumb or orig
            if img_url and not _is_bad_image_url(img_url):
                title = str(data.get("title") or clean_query).strip()
                out.append({
                    "score": 360 + bonus,
                    "image_url": img_url,
                    "thumbnail": orig or img_url,
                    "title": title,
                    "source": f"Wikipédia Oficial ({lang.upper()})",
                    "url": ((data.get("content_urls") or {}).get("desktop") or {}).get("page") or "",
                })
                if len(out) >= 1 and lang == "pt":
                    continue
        except Exception:
            continue
    return out


def _collect_wikimedia_commons(
    query_text: str,
    subject_tokens: list[str],
    numeric_tokens: list[str],
) -> list[dict[str, Any]]:
    """Consulta Wikimedia Commons (domínio público / Creative Commons) para fotos limpas de qualquer assunto."""
    out: list[dict[str, Any]] = []
    try:
        c_url = (
            "https://commons.wikimedia.org/w/api.php?action=query&generator=search"
            f"&gsrnamespace=6&gsrsearch={urllib.parse.quote(query_text)}&gsrlimit=6"
            "&prop=imageinfo&iiprop=url|mime|size&iiurlwidth=960&format=json"
        )
        req = urllib.request.Request(c_url, headers={"User-Agent": "EloNeuralDesktop/2.5 (https://eloneural.com)"})
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        pages = (data.get("query") or {}).get("pages") or {}
        for _, pval in pages.items():
            title = str(pval.get("title") or "").replace("File:", "").strip()
            t_low = title.lower()
            info_list = pval.get("imageinfo") or []
            if not info_list:
                continue
            info = info_list[0]
            mime = str(info.get("mime") or "").lower()
            if mime not in ("image/jpeg", "image/png", "image/webp"):
                continue
            width = int(info.get("width") or 0)
            height = int(info.get("height") or 0)
            if width < 280 or height < 220:
                continue
            if numeric_tokens and not all(num in t_low for num in numeric_tokens):
                continue
            img_url = str(info.get("thumburl") or info.get("url") or "").strip()
            if not img_url or _is_bad_image_url(img_url):
                continue
            matches = sum(1 for st in subject_tokens if st in t_low)
            score = 105 + matches * 32
            if any(w in t_low for w in ("diagram", "chart", "logo", "flag", "map", "icon")):
                score -= 60
            out.append({
                "score": score,
                "image_url": img_url,
                "thumbnail": img_url,
                "title": title.rsplit(".", 1)[0] or query_text,
                "source": "Wikimedia Commons",
                "url": str(info.get("descriptionurl") or img_url),
            })
    except Exception:
        pass
    return out


def _looks_like_image_bytes(raw: bytes, content_type: str) -> bool:
    ctype = str(content_type or "").lower()
    if "text/html" in ctype or "application/json" in ctype or "text/plain" in ctype:
        return False
    if raw.lstrip().startswith((b"<html", b"<!doctype", b"<HTML", b"{")):
        return False
    if ctype.startswith("image/"):
        return True
    if any(raw.startswith(sig) for sig in _IMAGE_MAGIC_SIGNATURES):
        return True
    return raw.startswith(b"RIFF") and b"WEBP" in raw[:16]


def _fetch_validated_image(candidate: dict[str, Any], min_dim: int = 180) -> Optional[dict[str, Any]]:
    """Baixa bytes reais da imagem, valida cabeçalho/dimensão mínima e prepara miniatura JPEG para inspeção visual."""
    urls_to_try = [candidate.get("image_url", "")]
    thumb_url = candidate.get("thumbnail") or ""
    if thumb_url and thumb_url not in urls_to_try:
        urls_to_try.append(thumb_url)

    for url in urls_to_try:
        if not url or _is_bad_image_url(url):
            continue
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": _IMAGE_HTTP_UA, "Accept": "image/avif,image/webp,image/png,image/jpeg,image/*;q=0.8"},
            )
            with urllib.request.urlopen(req, timeout=2.0) as resp:
                status = getattr(resp, "status", 200)
                if status and int(status) >= 400:
                    continue
                ctype = ""
                headers_obj = getattr(resp, "headers", None)
                if headers_obj is not None:
                    ctype = str(headers_obj.get("Content-Type", ""))
                raw = resp.read(1024 * 1024)
            if not raw or len(raw) < 512 or not _looks_like_image_bytes(raw, ctype):
                continue

            from PIL import Image
            with Image.open(io.BytesIO(raw)) as img:
                img.load()
                width, height = img.size
                if width < min_dim or height < min_dim:
                    continue
                aspect = max(width, height) / max(1, min(width, height))
                if aspect > 6.5:
                    continue
                rgb = img.convert("RGB")
                rgb.thumbnail((384, 384))
                out_buf = io.BytesIO()
                rgb.save(out_buf, format="JPEG", quality=72)
                vision_bytes = out_buf.getvalue()

            enriched = dict(candidate)
            enriched["image_url"] = url
            enriched["width"] = width
            enriched["height"] = height
            enriched["vision_jpeg"] = vision_bytes
            return enriched
        except Exception:
            continue
    return None


def _parse_vision_json(raw_text: str) -> Optional[dict[str, Any]]:
    txt = str(raw_text or "").strip()
    if not txt:
        return None
    if txt.startswith("```"):
        txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt, flags=re.IGNORECASE | re.DOTALL).strip()
    try:
        parsed = json.loads(txt)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        m = re.search(r"\{[\s\S]*\}", txt)
        if m:
            try:
                parsed = json.loads(m.group(0))
                return parsed if isinstance(parsed, dict) else None
            except Exception:
                return None
    return None


def _verify_image_candidates_with_vision(clean_query: str, batch: list[dict[str, Any]]) -> Optional[dict[str, Any]]:
    """Usa Gemini Vision rápido com cadeia de fallback para aprovar apenas imagem fiel à busca."""
    if not batch:
        return None
    try:
        import elo_config
        from google import genai
        from google.genai import types
        import chatbot_gemini_text

        _, api_key = elo_config.get_active_api_key()
        if not api_key:
            return None

        parts: list[Any] = [
            types.Part.from_text(
                text=(
                    f"Avalie visualmente estas {len(batch)} imagens candidatas para a busca do usuário: \"{clean_query}\".\n"
                    "Rejeite (approved=false) qualquer imagem que: mostre pessoas/crianças/eventos/palestras quando o pedido for sobre objeto/planeta/paisagem/produto; "
                    "tenha marca d'água pesada; esteja borrada/ilegível; ou não corresponda fielmente ao assunto pedido.\n"
                    "Responda EXCLUSIVAMENTE em JSON válido com este formato:\n"
                    '{"best_index": 0, "evaluations": [{"index": 0, "approved": true, "reason": "motivo curto"}]}'
                )
            )
        ]
        for idx, cand in enumerate(batch):
            parts.append(types.Part.from_text(text=f"Candidato {idx} | Título: {cand.get('title', '')} | Fonte: {cand.get('source', '')}"))
            parts.append(types.Part.from_bytes(data=cand["vision_jpeg"], mime_type="image/jpeg"))

        fast_http_options = {
            "api_version": "v1beta",
            "timeout": 12000,
            "retry_options": {"attempts": 1},
        }
        client = genai.Client(api_key=api_key, http_options=fast_http_options)
        try:
            models = chatbot_gemini_text._build_text_model_chain("gemini-3.6-flash")
            for mdl in models:
                try:
                    resp = client.models.generate_content(
                        model=mdl,
                        contents=types.Content(role="user", parts=parts),
                        config=types.GenerateContentConfig(
                            temperature=0.1,
                            response_mime_type="application/json",
                        ),
                    )
                    parsed = _parse_vision_json(getattr(resp, "text", "") or "")
                    if parsed is not None:
                        return parsed
                except Exception as e:
                    logger.debug(f"[vision_curation] Tentativa com {mdl} falhou ({e}); acionando próximo modelo.")
                    continue
        finally:
            try:
                client.close()
            except Exception:
                pass
    except Exception as e:
        logger.warning(f"[vision_curation] Inspeção visual indisponível ({e}); usando fallback técnico.")
    return None
