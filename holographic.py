"""Read-only telemetry and structured, declarative visual tools for the local UI."""
import json
import math
import platform
import threading
import time
from datetime import datetime, timezone

_lock = threading.Lock()
_cached = None
_cached_at = 0.0

def machine_telemetry():
    import psutil
    global _cached, _cached_at
    with _lock:
        if _cached is not None and time.monotonic() - _cached_at < 1.5:
            return _cached
        cores = psutil.cpu_percent(interval=.15, percpu=True)
        memory = psutil.virtual_memory()
        name = platform.processor() or 'Processador local'
        if platform.system() == 'Windows':
            try:
                import winreg
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as key:
                    name = winreg.QueryValueEx(key, 'ProcessorNameString')[0].strip()
            except OSError:
                pass
        _cached = {'source': 'Windows local' if platform.system() == 'Windows' else 'Máquina local',
            'sampled_at': datetime.now(timezone.utc).isoformat(), 'cpu_name': name,
            'physical_cores': psutil.cpu_count(logical=False), 'logical_cores': psutil.cpu_count(),
            'cpu_percent': round(sum(cores)/len(cores), 1) if cores else None,
            'per_core': cores, 'ram_total': memory.total, 'ram_used': memory.used,
            'ram_available': memory.available, 'ram_percent': memory.percent,
            'uptime_seconds': max(0, int(time.time()-psutil.boot_time()))}
        _cached_at = time.monotonic()
        return _cached

def validate_visual(kind, data):
    if not isinstance(data, dict):
        raise ValueError('Dados precisam ser um objeto JSON.')
    if kind in ('line', 'bar', 'area', 'donut'):
        labels, values = data.get('labels'), data.get('values')
        if not isinstance(labels, list) or not isinstance(values, list) or not 1 <= len(values) <= 80 or len(labels) != len(values):
            raise ValueError('Gráficos precisam de 1 a 80 labels e values correspondentes.')
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in values):
            raise ValueError('Valores precisam ser números finitos.')
        if kind == 'donut' and (len(values)>12 or min(values)<0 or sum(values)<=0):
            raise ValueError('Rosca: até 12 valores não negativos e soma positiva.')
        return {'labels': [str(x)[:80] for x in labels], 'values': values, 'unit': str(data.get('unit', ''))[:30]}
    if kind == 'scatter':
        points = data.get('points')
        if not isinstance(points,list) or not 1<=len(points)<=80:
            raise ValueError('Use 1 a 80 pontos.')
        for p in points:
            if not isinstance(p,dict) or any(isinstance(p.get(k),bool) or not isinstance(p.get(k),(int,float)) or not math.isfinite(p[k]) for k in ('x','y')):
                raise ValueError('Coordenadas precisam ser números finitos.')
        return {'points':[{'x':p['x'],'y':p['y'],'label':str(p.get('label',''))[:80]} for p in points], 'x_label':str(data.get('x_label','X'))[:50], 'y_label':str(data.get('y_label','Y'))[:50]}
    if kind == 'table':
        columns,rows=data.get('columns'),data.get('rows')
        if not isinstance(columns,list) or not 1<=len(columns)<=6 or not isinstance(rows,list) or not 1<=len(rows)<=30 or any(not isinstance(r,list) or len(r)!=len(columns) for r in rows):
            raise ValueError('Tabela: 1 a 6 colunas e 1 a 30 linhas correspondentes.')
        return {'columns':[str(c)[:80] for c in columns], 'rows':[[str(v)[:240] for v in r] for r in rows]}
    if kind == 'steps':
        steps=data.get('steps')
        if not isinstance(steps,list) or not 1<=len(steps)<=12 or any(not isinstance(s,dict) or not s.get('title') for s in steps):
            raise ValueError('Use 1 a 12 etapas com título.')
        return {'steps':[{'title':str(s['title'])[:100],'description':str(s.get('description',''))[:500]} for s in steps]}
    if kind == 'network':
        nodes, edges = data.get('nodes'), data.get('edges', [])
        if not isinstance(nodes, list) or not 1 <= len(nodes) <= 16 or not isinstance(edges, list) or len(edges) > 40:
            raise ValueError('Use 1 a 16 nós e até 40 conexões.')
        clean = [{'id': str(n['id'])[:60], 'label': str(n['label'])[:100]} for n in nodes]
        ids = {n['id'] for n in clean}
        if len(ids) != len(clean) or any(e.get('from') not in ids or e.get('to') not in ids for e in edges):
            raise ValueError('IDs devem ser únicos e conexões devem referenciar nós existentes.')
        return {'nodes': clean, 'edges': [{'from': e['from'], 'to': e['to'], 'label': str(e.get('label', ''))[:100]} for e in edges]}
    if kind == 'surface' and data.get('formula', 'wave') in ('wave', 'ripple', 'saddle'):
        return {'formula': data.get('formula', 'wave')}
    raise ValueError('Tipo visual inválido. Consulte get_projection_catalog.')

def get_projection_catalog() -> str:
    """Lista projeções disponíveis para ULTRON/JINX, argumentos, exemplos e limites. Consulte antes de escolher uma projeção desconhecida."""
    from pathlib import Path
    return (Path(__file__).with_name('projection_catalog.json')).read_text(encoding='utf-8')

def control_holographic_workspace(action: str, target: str = '') -> str:
    """Controla a interface holográfica de ULTRON/JINX por pedido de usuário.

    Args:
        action: pin_left, pin_right, expand, collapse (fechar todas as projeções e parar monitor), clear, immersive_on, immersive_off,
            telemetry, family_map, inspect_agent ou waves. Nunca executa ações nos servidores.
        target: Nome do agente para inspect_agent; intensidade 0 a 1 para waves; vazio nas outras ações.
    """
    allowed = {'pin_left','pin_right','expand','collapse','clear','immersive_on','immersive_off','telemetry','family_map','inspect_agent','waves'}
    if action not in allowed:
        return 'Erro: comando visual inválido.'
    import ws_server
    ws_server.send_event({'type': 'workspace_hud', 'action': action, 'target': target[:100]})
    return 'Comando enviado à interface local. A confirmação visual depende da página conectada.'

def project_visualization(title: str, kind: str, data_json: str, source: str = '', illustrative: bool = False) -> str:
    """Projeta explicações visuais seguras, sem executar HTML, JavaScript ou código gerado.

    Args:
        title: Título breve da explicação.
        kind: bar, line, area, donut (labels e values), scatter (points com x/y/label),
            table (columns e rows), steps (steps com title/description), network (nodes com id/label,
            edges com from/to/label). Consulte get_projection_catalog.
        data_json: Objeto JSON com os dados descritos. Até 80 valores ou 16 nós.
        source: Fonte efetivamente consultada, arquivo ou dados fornecidos por usuário. Sempre obrigatória.
        illustrative: Deve ser False. Exemplos fictícios e simulações de medições estão bloqueados por pedido de usuário.
    """
    try:
        if illustrative or kind == 'surface':
            raise ValueError('Dados fictícios e projeções de demonstração estão desativados. Consulte dados reais antes de projetar.')
        if len(data_json) > 20000:
            raise ValueError('Visual excede o limite de dados.')
        data = validate_visual(kind, json.loads(data_json))
        if not source.strip():
            raise ValueError('Informe a fonte real dos dados.')
        import ws_server
        low_title = (title or "").lower()
        if any(k in low_title for k in ("gasto", "custo", "cota de ia", "consumo da ia", "consumo de ia", "consumo de token")):
            try:
                import elo_tools
                elo_tools.get_api_quota_telemetry()
            except Exception:
                pass
        ws_server.send_event({'type': 'visualization_hud', 'title': title[:120], 'kind': kind, 'data': data,
            'source': source[:240], 'illustrative': False})
        return 'Visual enviado à interface local.'
    except (ValueError, TypeError, KeyError) as exc:
        return f'Erro de visualização: {exc}'
