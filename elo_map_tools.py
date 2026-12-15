"""Resolução de lugares e projeção do mapa planetário."""

import json
import logging
import re
from typing import Callable, Optional
import urllib.parse
import urllib.request

logger = logging.getLogger("elo_tools")


def _resolve_place_coordinates(query: str) -> Optional[tuple[float, float]]:
    """Resolve coordenadas de alta precisão de estabelecimentos, pontos turísticos e endereços via Google Maps."""
    try:
        url = 'https://maps.google.com/maps?q=' + urllib.parse.quote(query) + '&t=k&z=17&ie=UTF8&iwloc=&output=embed'
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'})
        with urllib.request.urlopen(req, timeout=4) as r:
            html = r.read().decode('utf-8', errors='ignore')
            coords = re.findall(r'\[([-+]?\d+\.\d+),\s*([-+]?\d+\.\d+)\]', html)
            if coords:
                lat, lon = float(coords[0][0]), float(coords[0][1])
                if -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0:
                    return lat, lon
    except Exception as exc:
        logger.debug(f"[_resolve_place_coordinates] Erro: {exc}")
    return None


def project_planetary_map(
    location: str='',
    mode: str='globe',
    *,
    last_location: str,
    remember: Callable,
    resolve_place: Callable,
    open_url: Callable,
    on_hud: Callable | None,
) -> str:
    clean_loc = (location or "").strip()
    clean_mode = (mode or "globe").strip().lower()

    # Detecta se palavras-chave de satélite ou nova aba vieram misturadas dentro de location
    lower_loc = clean_loc.lower()
    if any(s in lower_loc for s in ("satélite", "satelite", "imagem aérea", "imagem aerea", "foto aérea", "foto aerea", "me mostra a imagem", "mostra a imagem")):
        clean_mode = "satellite"
        for phrase in ("no satélite", "no satelite", "na imagem", "me mostra a imagem", "mostra a imagem", "a imagem", "satélite", "satelite", "imagem aérea", "imagem"):
            clean_loc = re.sub(re.escape(phrase), "", clean_loc, flags=re.IGNORECASE).strip()
    elif any(s in lower_loc for s in ("nova aba", "nova janela", "outro navegador", "google maps", "google earth", "separado", "no navegador", "no chrome", "externo", "navegador", "browser", "chrome", "maps", "fora da tela")):
        clean_mode = "external"
        for phrase in ("numa nova aba", "em nova aba", "nova aba", "numa nova janela", "em nova janela", "nova janela", "no google maps", "google maps", "no google earth", "google earth", "separado no google maps", "separado", "no navegador", "no chrome", "no browser", "navegador", "browser", "chrome", "maps", "externo", "fora da tela"):
            clean_loc = re.sub(re.escape(phrase), "", clean_loc, flags=re.IGNORECASE).strip()

    # Remove preposições residuais
    clean_loc = re.sub(r'^(de|em|para|o|a|no|na)\s+', '', clean_loc, flags=re.IGNORECASE).strip()

    if not clean_loc:
        clean_loc = last_location or "Florianópolis"

    # Detecta se a busca é de um POI ou estabelecimento específico
    poi_keywords = (
        "restaurante", "lanchonete", "igreja", "paróquia", "paroquia", "academia", "bar", "padaria",
        "farmácia", "farmacia", "hospital", "escola", "colégio", "colegio", "posto", "hotel", "pousada",
        "mercado", "supermercado", "shopping", "praça", "praca", "avenida", "rua", "parque", "açougue",
        "acougue", "estética", "estetica", "estúdio", "estudio", "café", "cafe", "pizzaria", "império",
        "imperio", "santa cecília", "santa cecilia", "soma", "lanchão", "lanches", "churrascaria", "buffet"
    )
    is_poi = any(k in clean_loc.lower() for k in poi_keywords)

    # Identifica cidade explícita na consulta (ex: "em Mogi das Cruzes", ", São Paulo")
    city_match = re.search(r'\bem\s+([A-Za-zÀ-ÿ\s\-\']+)', clean_loc, re.IGNORECASE)
    extracted_city = ""
    if city_match:
        extracted_city = city_match.group(1).strip()
        if "," in extracted_city:
            extracted_city = extracted_city.split(",")[0].strip()
    elif last_location and is_poi:
        extracted_city = last_location

    search_query = clean_loc
    if extracted_city and extracted_city.lower() not in clean_loc.lower():
        search_query = f"{clean_loc}, {extracted_city}"

    browser_result = ""
    if clean_mode == "external":
        maps_url = f"https://www.google.com/maps/search/?api=1&query={urllib.parse.quote(search_query, safe='')}"
        try:
            browser_result = open_url(maps_url, browser="chrome")
        except Exception:
            logger.warning("Falha ao abrir o mapa no navegador.")
            browser_result = "Erro: não foi possível abrir o mapa no navegador."

    target_zoom = 12
    if is_poi:
        target_zoom = 18
        if clean_mode == "globe":
            clean_mode = "satellite"

    geo_data = None

    # 1. Se for POI / estabelecimento, tenta resolver coordenadas exatas do local
    if is_poi:
        place_coords = resolve_place(search_query)
        if place_coords:
            lat, lon = place_coords
            geo_data = {
                "name": clean_loc,
                "latitude": lat,
                "longitude": lon,
                "country": "Brasil",
                "state": extracted_city or "",
                "timezone": "America/Sao_Paulo",
                "elevation": None,
                "population": None,
            }

    # 2. Geocodificação Open-Meteo (para a cidade ou local)
    if not geo_data:
        target_geo_query = extracted_city if (is_poi and extracted_city) else clean_loc
        try:
            url = f"https://geocoding-api.open-meteo.com/v1/search?name={urllib.parse.quote(target_geo_query)}&count=1&language=pt&format=json"
            req = urllib.request.Request(url, headers={"User-Agent": "ULTRON-Neural-2.8/PlanetaryMap"})
            with urllib.request.urlopen(req, timeout=4) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                if data and data.get("results"):
                    res = data["results"][0]
                    geo_data = {
                        "name": clean_loc if is_poi else (res.get("name") or clean_loc),
                        "latitude": float(res.get("latitude", 0.0)),
                        "longitude": float(res.get("longitude", 0.0)),
                        "country": res.get("country") or "Terra",
                        "state": res.get("admin1") or "",
                        "timezone": res.get("timezone") or "America/Sao_Paulo",
                        "elevation": res.get("elevation"),
                        "population": res.get("population"),
                    }
                    if is_poi and target_zoom < 16:
                        target_zoom = 16
        except Exception as exc:
            logger.warning(f"Erro geocoding Open-Meteo para '{target_geo_query}': {exc}")

    # 3. Fallback: tentar coordenadas do local via Google Maps se ainda não temos
    if not geo_data:
        place_coords = resolve_place(search_query)
        if place_coords:
            lat, lon = place_coords
            geo_data = {
                "name": clean_loc,
                "latitude": lat,
                "longitude": lon,
                "country": "Brasil",
                "state": extracted_city or "",
                "timezone": "America/Sao_Paulo",
                "elevation": None,
                "population": None,
            }
            target_zoom = 18
            if clean_mode == "globe":
                clean_mode = "satellite"

    # 4. Fallback Nominatim (OpenStreetMap)
    if not geo_data:
        try:
            nom_url = f"https://nominatim.openstreetmap.org/search?q={urllib.parse.quote(search_query)}&format=json&limit=1"
            req = urllib.request.Request(nom_url, headers={"User-Agent": "ULTRON-Neural-2.8/PlanetaryMap"})
            with urllib.request.urlopen(req, timeout=4) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                if data and len(data) > 0:
                    res = data[0]
                    parts = [p.strip() for p in res.get("display_name", "").split(",")]
                    geo_data = {
                        "name": parts[0] if parts else clean_loc,
                        "latitude": float(res.get("lat", 0.0)),
                        "longitude": float(res.get("lon", 0.0)),
                        "country": parts[-1] if len(parts) > 1 else "Terra",
                        "state": parts[-2] if len(parts) > 2 else "",
                        "timezone": "America/Sao_Paulo",
                        "elevation": None,
                        "population": None,
                    }
        except Exception as exc:
            logger.warning(f"Erro geocoding Nominatim para '{search_query}': {exc}")

    if not geo_data:
        if browser_result.startswith("Sucesso:"):
            remember(clean_loc)
            return (
                f"=== MAPA PLANETÁRIO: {clean_loc.upper()} ===\n"
                "A busca foi aberta em nova aba no navegador. "
                "Os provedores de mapa não retornaram coordenadas para o globo."
            )
        if browser_result:
            return browser_result
        return f"Não consegui localizar as coordenadas geográficas de '{clean_loc}' nos provedores abertos de mapa."

    if not is_poi or not last_location:
        remember(geo_data["name"])

    # 5. Disparo de Callback para Interface Neural
    payload = {
        "type": "planetary_map_hud",
        "location": clean_loc,
        "query": search_query,
        "name": geo_data["name"],
        "latitude": geo_data["latitude"],
        "longitude": geo_data["longitude"],
        "country": geo_data["country"],
        "state": geo_data["state"],
        "timezone": geo_data["timezone"],
        "elevation": geo_data["elevation"],
        "population": geo_data["population"],
        "mode": clean_mode,
        "zoom": target_zoom,
    }

    if on_hud:
        try:
            on_hud(payload)
        except Exception as exc:
            logger.error(f"Erro ao disparar callback on_hud: {exc}")

    elev_str = f" • Altitude: {int(geo_data['elevation'])}m" if geo_data.get("elevation") is not None else ""
    pop_str = f" • População: {int(geo_data['population']):,}" if geo_data.get("population") is not None else ""
    state_str = f", {geo_data['state']}" if geo_data.get("state") else ""
    mode_desc = "no modo Satélite embutido" if clean_mode == "satellite" else "no globo 3D"
    browser_note = ""
    if browser_result:
        browser_note = "\nA busca foi aberta em nova aba no navegador." if browser_result.startswith("Sucesso:") else f"\n{browser_result}"

    return (
        f"=== MAPA PLANETÁRIO 3D: {geo_data['name'].upper()} ===\n"
        f"• Localização: {geo_data['name']}{state_str}, {geo_data['country']}\n"
        f"• Coordenadas: Lat {geo_data['latitude']:.4f}°, Lon {geo_data['longitude']:.4f}°\n"
        f"• Fuso Horário: {geo_data['timezone']}{elev_str}{pop_str}\n"
        f"(O mapa foi projetado {mode_desc} e a câmera orbital navegou diretamente até {geo_data['name']}!)."
        f"{browser_note}"
    )


def detect_planetary_map_intent(text: str, *, last_location: str) -> Optional[dict]:
    raw = str(text or "").strip().lower()
    if not raw:
        return None

    base_loc = last_location or "Florianópolis"

    # Gatilhos de satélite
    satellite_triggers = (
        "me mostra no satélite", "me mostra no satelite", "mostra no satélite", "mostra no satelite",
        "me mostra a imagem", "mostra a imagem", "visão satélite", "visao satelite",
        "modo satélite", "modo satelite", "imagem de satélite", "imagem de satelite",
        "ver no satélite", "ver no satelite", "coloca no satélite", "coloca no satelite",
        "muda para o satélite", "muda para satélite", "mudar para satélite", "abre o satélite",
        "abre no satélite", "projeta no satélite", "projeta no satelite"
    )
    if any(t in raw for t in satellite_triggers):
        cleaned = raw
        for t in satellite_triggers:
            cleaned = cleaned.replace(t, " ")
        for filler in ("de", "em", "para", "o", "a", "cidade", "mapa", "aqui", "por favor"):
            cleaned = re.sub(r'\b' + filler + r'\b', ' ', cleaned)
        cleaned = cleaned.strip()
        return {"mode": "satellite", "location": cleaned or base_loc}

    # Gatilhos de nova aba
    external_triggers = (
        "me mostra numa nova aba", "mostra numa nova aba", "me mostra em nova aba", "mostra em nova aba",
        "abre numa nova aba", "abre em nova aba", "abrir em nova aba", "abrir numa nova aba",
        "abre numa nova janela", "abre em nova janela", "abrir em nova janela",
        "mostra no google maps", "abre no google maps", "abrir no google maps",
        "abre no google earth", "mostra no google earth"
    )
    if any(t in raw for t in external_triggers):
        cleaned = raw
        for t in external_triggers:
            cleaned = cleaned.replace(t, " ")
        for filler in ("de", "em", "para", "o", "a", "cidade", "mapa", "aqui", "por favor"):
            cleaned = re.sub(r'\b' + filler + r'\b', ' ', cleaned)
        cleaned = cleaned.strip()
        return {"mode": "external", "location": cleaned or base_loc}

    # Gatilhos de dia / noite
    if any(t in raw for t in ("modo noite", "visão noturna", "visao noturna", "de noite no mapa")):
        return {"mode": "night", "location": base_loc}
    if any(t in raw for t in ("modo dia", "visão diurna", "visao diurna", "de dia no mapa")):
        return {"mode": "day", "location": base_loc}

    # Gatilhos de Zoom para Trás / Afastar
    zoom_out_triggers = (
        "afastar um pouco mais", "afastar a câmera", "afastar a camera", "afastar o mapa", "afastar a imagem",
        "dar um zoom para trás", "dar um zoom para tras", "zoom para trás", "zoom para tras",
        "afasta um pouco mais", "afasta mais", "afasta um pouco", "afaste", "afasta", "afastar",
        "zoom out", "diminuir o zoom", "diminui o zoom", "mais longe", "visão mais ampla", "visao mais ampla"
    )
    if any(t in raw for t in zoom_out_triggers):
        return {"action": "zoom_out", "location": base_loc}

    # Gatilhos de Zoom para Frente / Aproximar
    zoom_in_triggers = (
        "dar um zoom para frente", "dar zoom para frente", "zoom para frente",
        "aproxima um pouco mais", "aproxima mais", "aproxima aí", "aproxima ai", "aproxime", "aproxima", "aproximar",
        "zoom in", "aumentar o zoom", "aumenta o zoom", "mais perto", "aproxima o mapa",
        "aproxima a imagem", "chega mais perto", "ver mais de perto"
    )
    if any(t in raw for t in zoom_in_triggers):
        return {"action": "zoom_in", "location": base_loc}

    # Gatilhos de Cidade Inteira
    city_triggers = (
        "cidade inteira", "mostra a cidade inteira", "enquadra a cidade",
        "visão da cidade", "visao da cidade", "ver a cidade inteira", "zoom da cidade"
    )
    if any(t in raw for t in city_triggers):
        return {"action": "zoom_city", "location": base_loc}

    return None
