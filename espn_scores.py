"""ESPN scoreboard queries shared by ULTRON and JINX. No keys, scraping or polling."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
import re
import unicodedata
import urllib.parse
import urllib.request

BRT = timezone(timedelta(hours=-3))
BASE_URL = 'https://site.api.espn.com/apis/site/v2/sports'
# Explicit competition requests restrict coverage; otherwise soccer/all covers
# competitions present in ESPN's aggregate feed, not just this alias list.
LEAGUES = {
    'brasileirao': ('soccer', 'bra.1', 'Brasileirão Série A'),
    'serie a': ('soccer', 'bra.1', 'Brasileirão Série A'),
    'serie b': ('soccer', 'bra.2', 'Brasileirão Série B'),
    'serie c': ('soccer', 'bra.3', 'Brasileirão Série C'),
    'copa do brasil': ('soccer', 'bra.copa_do_brazil', 'Copa do Brasil'),
    'champions league': ('soccer', 'uefa.champions', 'Champions League'),
    'champions': ('soccer', 'uefa.champions', 'Champions League'),
    'liga dos campeoes': ('soccer', 'uefa.champions', 'Champions League'),
    'europa league': ('soccer', 'uefa.europa', 'Europa League'),
    'premier league': ('soccer', 'eng.1', 'Premier League'),
    'ingles': ('soccer', 'eng.1', 'Premier League'),
    'la liga': ('soccer', 'esp.1', 'LaLiga'),
    'laliga': ('soccer', 'esp.1', 'LaLiga'),
    'espanhol': ('soccer', 'esp.1', 'LaLiga'),
    'libertadores': ('soccer', 'conmebol.libertadores', 'Libertadores'),
    'sul americana': ('soccer', 'conmebol.sudamericana', 'Sul-Americana'),
    'sudamericana': ('soccer', 'conmebol.sudamericana', 'Sul-Americana'),
    'serie a italiana': ('soccer', 'ita.1', 'Serie A Italiana'),
    'serie a tim': ('soccer', 'ita.1', 'Serie A Italiana'),
    'italiano': ('soccer', 'ita.1', 'Serie A Italiana'),
    'bundesliga': ('soccer', 'ger.1', 'Bundesliga'),
    'alemao': ('soccer', 'ger.1', 'Bundesliga'),
    'ligue 1': ('soccer', 'fra.1', 'Ligue 1'),
    'mls': ('soccer', 'usa.1', 'MLS'),
    'nba': ('basketball', 'nba', 'NBA'),
    'basquete': ('basketball', 'nba', 'NBA'),
    'nfl': ('football', 'nfl', 'NFL'),
    'futebol americano': ('football', 'nfl', 'NFL'),
    'mlb': ('baseball', 'mlb', 'MLB'),
    'beisebol': ('baseball', 'mlb', 'MLB'),
    'nhl': ('hockey', 'nhl', 'NHL'),
    'hoquei': ('hockey', 'nhl', 'NHL'),
}
ALIASES = {
    'psg': 'paris saint germain', 'paris saint germain': 'paris saint germain',
    'man city': 'manchester city', 'man united': 'manchester united',
    'man utd': 'manchester united', 'spfc': 'sao paulo',
    'galo': 'atletico mineiro', 'atletico mg': 'atletico mineiro',
    'athletico pr': 'athletico paranaense', 'atletico pr': 'athletico paranaense',
    'inter de milao': 'internazionale', 'inter milan': 'internazionale',
    'bayern de munique': 'bayern munich', 'bayern munchen': 'bayern munich',
    'selecao brasileira': 'brazil', 'brasil': 'brazil', 'alemanha': 'germany',
    'espanha': 'spain', 'franca': 'france', 'inglaterra': 'england',
}
STOP = set('''elo maya por favor me mostra mostre mostrar traga traz veja ver consulta consulte
pesquisa pesquise busca busque procurar procura quero queria saber diga diz fala fale informa
informe conta conte qual quais como esta estao ta tao o a os as um uma de do da dos das
no na nos nas em e entre com contra versus vs x sobre para pra agora ao vivo hoje ontem amanha
anteontem jogo jogos jogando joga jogam jogou partida partidas placar placares resultado
resultados quanto foi era sao foram ganhou venceu perdeu empatou terminou acabou ja
atrasado atrasados atrasada atrasadas passado passados passada passadas ultimo ultimos
ultima ultimas anterior anteriores final historico retrospecto futuros futuro
andamento tempo real futebol esporte esportes espn google proximo proximos proxima proximas
quando agenda calendario seguinte campeonato liga acontecendo atual atualizado atualiza
atualize atualizacao minuto minutos pontos gol gols situacao status time times nesse neste
desse deste esse este isso ai aqui tudo todos todas mundial dia vai que tem semana''' .split())

_PAST_SCORE_RE = re.compile(
    r'\b(ontem|anteontem|atrasad[oa]s?|passad[oa]s?|ultim[oa]s?|anterior|anteriores|'
    r'quanto foi|como foi|quem ganhou|ganhou|perdeu|empatou|terminou|acabou|'
    r'ja jogou|ja acabou|resultado final|placar final|historico|retrospecto)\b'
)
_UPCOMING_RE = re.compile(
    r'\b(proxim[oa]s?|agenda|calendario|quando|vai jogar|joga hoje|joga amanha|'
    r'que dia|confronto|adversario|futuros?|tem jogo)\b'
)


def extract_explicit_query_date(query, now=None):
    """Extrai data DD/MM ou DD/MM/YYYY da consulta, quando informada explicitamente."""
    now = now or datetime.now(BRT)
    m = re.search(r'\b(\d{1,2})[/\-](\d{1,2})(?:[/\-](\d{2,4}))?\b', str(query or ''))
    if not m:
        return None
    day_num = int(m.group(1))
    month_num = int(m.group(2))
    year_raw = m.group(3)
    if year_raw:
        year_num = int(year_raw)
        if year_num < 100:
            year_num += 2000
    else:
        year_num = now.year
    try:
        return datetime(year_num, month_num, day_num, tzinfo=BRT).date()
    except ValueError:
        return None


def wants_past_scores(query, now=None):
    """Retorna True somente quando o usuário pediu placar de jogo passado, encerrado ou atrasado."""
    now = now or datetime.now(BRT)
    q = normalize(query)
    if _PAST_SCORE_RE.search(q):
        return True
    explicit_date = extract_explicit_query_date(query, now=now)
    if explicit_date and explicit_date < now.date():
        return True
    return False


def normalize(text):
    plain = ''.join(c for c in unicodedata.normalize('NFKD', str(text).lower()) if not unicodedata.combining(c))
    return ' '.join(re.findall(r'[a-z0-9]+', plain))


def canonical(text):
    text = normalize(text)
    for alias in sorted(ALIASES, key=len, reverse=True):
        text = re.sub(r'\b' + re.escape(alias) + r'\b', ALIASES[alias], text)
    return text


def scoreboard_url(sport, league, dates=None):
    params = {'limit': 1000}
    if dates:
        params['dates'] = dates
    return f'{BASE_URL}/{sport}/{league}/scoreboard?' + urllib.parse.urlencode(params)


def fetch_raw(sport, league, dates=None):
    req = urllib.request.Request(scoreboard_url(sport, league, dates), headers={'Accept': 'application/json'})
    with urllib.request.urlopen(req, timeout=8) as response:
        # Bound an unexpectedly large upstream response before decoding.
        raw = response.read(12_000_001)
    if len(raw) > 12_000_000:
        raise ValueError('ESPN response too large')
    data = json.loads(raw)
    if not isinstance(data, dict) or not isinstance(data.get('events'), list):
        raise ValueError('Invalid ESPN scoreboard response')
    return data


def parse_event(event):
    competitions = event.get('competitions') or []
    competition = competitions[0] if competitions else {}
    status = event.get('status') or competition.get('status') or {}
    kind = status.get('type') or {}
    state = kind.get('state', 'unknown')
    code = kind.get('name', '')
    interrupted = any(word in code for word in ('POSTPONED', 'CANCELED', 'CANCELLED', 'SUSPENDED', 'DELAYED', 'ABANDONED'))
    live = state == 'in' and not interrupted
    upcoming = state == 'pre' and not interrupted
    detail = kind.get('detail') or kind.get('description') or 'Estado não informado'
    if interrupted:
        display = 'ADIADO' if 'POSTPONED' in code else 'INTERROMPIDO / NÃO INICIADO'
    elif live:
        display = 'AO VIVO — ' + ('Intervalo' if 'HALFTIME' in code else str(detail))
    elif state == 'post':
        display = 'ENCERRADO — ' + str(detail)
    elif upcoming:
        display = 'AGENDADO'
    else:
        display = str(detail)
    kickoff = ''
    raw_date = event.get('date') or competition.get('date') or ''
    try:
        date = datetime.fromisoformat(raw_date.replace('Z', '+00:00'))
        if date.tzinfo is None:
            date = date.replace(tzinfo=timezone.utc)
        kickoff = date.astimezone(BRT).strftime('%d/%m/%Y %H:%M BRT')
    except (ValueError, TypeError):
        pass
    teams = {}
    for competitor in competition.get('competitors') or []:
        side = competitor.get('homeAway')
        if side not in ('home', 'away'):
            continue
        team = competitor.get('team') or {}
        score = competitor.get('score', '-')
        if isinstance(score, dict):
            score = score.get('displayValue', score.get('value', '-'))
        teams[side] = {
            'id': str(team.get('id', '')), 'name': team.get('displayName') or team.get('name') or '',
            'short': team.get('shortDisplayName') or team.get('displayName') or '',
            'abbreviation': team.get('abbreviation', ''),
            'score': '-' if state == 'pre' else str(score if score is not None else '-'),
            'logo': team.get('logo', ''), 'color': team.get('color', ''),
        }
    source_url = next((link.get('href') for link in event.get('links', []) if str(link.get('href', '')).startswith('https://') and 'summary' in link.get('rel', [])), '')
    return {
        'id': str(event.get('id', '')), 'name': event.get('name', ''), 'short_name': event.get('shortName', ''),
        'status': display, 'status_desc': kind.get('description', ''), 'detail': display,
        'state': state, 'is_live': live, 'is_upcoming': upcoming, 'date': raw_date, 'kickoff': kickoff,
        'clock': status.get('displayClock', ''), 'period': status.get('period', 0),
        'home_team': teams.get('home', {}), 'away_team': teams.get('away', {}),
        'league': competition.get('altGameNote') or '', 'source_url': source_url,
    }


def query_scoreboard(query='', fetcher=fetch_raw, now=None):
    now = now or datetime.now(BRT)
    if now.tzinfo is None:
        now = now.replace(tzinfo=BRT)
    q = normalize(query)
    allow_past = wants_past_scores(query, now=now)
    explicit_date = extract_explicit_query_date(query, now=now)
    upcoming_hint = bool(_UPCOMING_RE.search(q))
    live_only = not upcoming_hint and not allow_past and bool(re.search(r'\b(ao vivo|agora|acontecendo|em andamento|tempo real)\b', q))
    league = ('soccer', 'all', 'Futebol — ESPN')
    remaining = q
    # Longest match prevents "serie a" stealing "serie a italiana".
    for alias in sorted(LEAGUES, key=len, reverse=True):
        if re.search(r'\b' + re.escape(alias) + r'\b', q):
            league = LEAGUES[alias]
            for related, info in LEAGUES.items():
                if info == league:
                    remaining = re.sub(r'\b' + re.escape(related) + r'\b', ' ', remaining)
            break
    # Remove tokens de data explícita (ex.: 18/11/2026) para não poluir busca por time
    remaining = re.sub(r'\b\d{1,2}\s+\d{1,2}(?:\s+\d{2,4})?\b', ' ', remaining)
    # Keep short team names (PSG, AZ, etc). Require every meaningful term;
    # never fall back to unrelated league matches after a team miss.
    terms = [word for word in canonical(remaining).split() if word not in STOP]
    day = now.date()
    if explicit_date is not None:
        day = explicit_date if allow_past else max(now.date(), explicit_date)
    elif 'ontem' in q.split():
        day -= timedelta(days=1)
        allow_past = True
    elif 'amanha' in q.split():
        day += timedelta(days=1)

    # Por padrão (sem pedido de placar passado/atrasado), sempre buscar da data solicitada em diante!
    future_window = not allow_past and not live_only and (upcoming_hint or bool(terms) or day >= now.date())
    past_window = allow_past and explicit_date is None and 'ontem' not in q.split()

    start = day.strftime('%Y%m%d')
    if future_window:
        dates = start + '-' + (day + timedelta(days=14)).strftime('%Y%m%d')
    elif past_window:
        dates = (day - timedelta(days=7)).strftime('%Y%m%d') + '-' + start
    elif live_only:
        dates = (day - timedelta(days=1)).strftime('%Y%m%d') + '-' + start
    else:
        dates = start
    sport, slug, label = league
    # ESPN's aggregate rejects date ranges: request explicit days instead.
    if slug == 'all':
        if future_window:
            days = [day + timedelta(days=i) for i in range(15)]
        elif past_window:
            days = [day - timedelta(days=i) for i in range(7, -1, -1)]
        elif live_only:
            days = [day - timedelta(days=1), day]
        else:
            days = [day]
        requested = [(sport, slug, label, d.strftime('%Y%m%d')) for d in days]
    else:
        requested = [(sport, slug, label, dates)]
    min_dt = now if day <= now.date() else datetime(day.year, day.month, day.day, 0, 0, tzinfo=BRT)
    errors, matches, sources = [], [], []
    checked = 0
    partial = False

    def retrieve(item):
        s, code, name, requested_date = item
        url = scoreboard_url(s, code, requested_date)
        try:
            data = fetcher(s, code, dates=requested_date)
            if not isinstance(data, dict) or not isinstance(data.get('events'), list):
                raise ValueError('Invalid payload')
            return item, data, url, None
        except Exception as exc:
            return item, None, url, type(exc).__name__

    with ThreadPoolExecutor(max_workers=min(5, len(requested))) as pool:
        responses = list(pool.map(retrieve, requested))
    for item, data, url, error in responses:
        if error:
            errors.append({'league':item[1], 'date':item[3], 'error':error})
            continue
        checked += 1
        sources.append(url)
        if len(data['events']) >= 1000:
            partial = True
        for raw in data['events']:
            try:
                match = parse_event(raw)
            except (AttributeError, TypeError, ValueError, KeyError):
                partial = True
                continue
            if not match['home_team'].get('name') or not match['away_team'].get('name'):
                partial = True
                continue
            haystack = set(canonical(' '.join(str(match[side].get(key, '')) for side in ('home_team','away_team') for key in ('name','short','abbreviation'))).split())
            if terms and not all(term in haystack for term in terms):
                continue
            if live_only and not match['is_live']:
                continue
            if not allow_past:
                if match.get('state') == 'post':
                    continue
                if not match.get('is_live'):
                    try:
                        match_dt = datetime.fromisoformat(match['date'].replace('Z', '+00:00'))
                        if match_dt.tzinfo is None:
                            match_dt = match_dt.replace(tzinfo=timezone.utc)
                        if match_dt < min_dt:
                            continue
                    except (ValueError, TypeError):
                        continue
                    if upcoming_hint and not match['is_upcoming']:
                        continue
            match['league'] = match['league'] or (data.get('leagues') or [{}])[0].get('name') or item[2]
            match['source_url'] = match['source_url'] or url
            matches.append(match)
    unique = {match['id'] or (match['name'], match['date']): match for match in matches}
    if allow_past:
        matches = sorted(unique.values(), key=lambda m: (m['date'], m['id']), reverse=True)
    else:
        matches = sorted(unique.values(), key=lambda m: (not m['is_live'], m['date'], m['id']))
    stamp = now.strftime('%d/%m/%Y %H:%M:%S BRT')
    if not checked:
        message = 'ESPN indisponível nesta consulta. Não foi possível verificar o placar; isso não significa que não exista jogo.'
        outcome = 'unavailable'
    elif not matches:
        message = ('Não encontrei partida ao vivo correspondente' if live_only else 'Não encontrei partida correspondente da data solicitada em diante') + ' na cobertura consultada da ESPN.'
        outcome = 'not_found'
    else:
        message = 'Dados consultados na ESPN (da data consultada em diante); podem ter atraso em relação à transmissão.' if not allow_past else 'Placar/histórico consultado na ESPN; pode ter atraso em relação à transmissão.'
        outcome = 'ok'
    if partial or errors and checked:
        message += ' Cobertura parcial: não é possível descartar jogos nos dias ou competições não consultados.'
    labels = list(dict.fromkeys(m['league'] for m in matches))
    mode_name = 'live' if live_only else ('past' if allow_past else ('upcoming' if future_window else 'day'))
    return {'league': labels[0] if len(labels)==1 else label, 'matches': matches, 'query': query,
            'outcome':outcome, 'message':message, 'partial':partial or bool(errors and checked),
            'queried_at':stamp, 'sources':sources, 'errors':errors, 'mode':mode_name,
            'allow_past': allow_past, 'reference_date': day.strftime('%d/%m/%Y'), 'source_label': 'ESPN'}


def format_scoreboard(data):
    lines = [data['message'], 'Consultado em ' + data['queried_at'] + '. Atualização por consulta, sem acompanhamento automático.']
    for match in data['matches'][:8]:
        home, away = match['home_team'], match['away_team']
        versus = f"{home['name']} x {away['name']}" if match['is_upcoming'] else f"{home['name']} {home['score']} x {away['score']} {away['name']}"
        lines.append(f"• {versus} | {match['status']} | {match['kickoff']} | {match['league']}\n  Fonte: {match['source_url']}")
    if len(data['matches']) > 8:
        lines.append(f"Mostrando 8 de {len(data['matches'])} partidas. Especifique o time ou campeonato para filtrar.")
    if not data['matches'] and data['sources']:
        lines.append('Fonte consultada: ' + data['sources'][0])
    return '\n'.join(lines)
