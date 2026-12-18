"""Reconhecimento facial local com sincronização opcional no Supabase.

A nuvem (Supabase, via REST/PostgREST) apenas guarda e sincroniza os vetores.
O reconhecimento roda 100% local, com NumPy, sobre o cache `faces_cache.npz`,
que continua funcionando offline. Nenhuma imagem é guardada: só vetores de 128
números por rosto, mais o nome da pessoa.

Dependência opcional: `face_recognition` (dlib). Sem ela, detectar/cadastrar
levanta `FaceDependencyError` com a instrução de instalação; o restante
(listar, remover, sincronizar, status) continua funcionando.
Veja docs/guias/RECONHECIMENTO-FACIAL.md (SQL do Supabase e passo a passo).
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import logging
import os
import sys
import threading
import types
from pathlib import Path
from typing import Any, Optional

import numpy as np

from commercial_paths import get_data_dir

LOG = logging.getLogger(__name__)

DIM = 128
DEFAULT_TOLERANCE = 0.5          # mais rígido que o padrão 0.6 do dlib
PAGE_SIZE = 1000
MAX_SIDE_LIVE = 640              # reconhecimento em frame da câmera
MAX_SIDE_REGISTER = 1024         # fotos de cadastro
MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_NAME = 80
UNKNOWN = 'Desconhecido'
INSTALL_HINT = (
    'O reconhecimento facial precisa do pacote opcional face_recognition (dlib). '
    'Veja docs/guias/RECONHECIMENTO-FACIAL.md para instalar.'
)


class FaceDependencyError(RuntimeError):
    """face_recognition/dlib não está instalado."""


class FaceCloudError(RuntimeError):
    """Supabase não configurado ou respondeu com erro."""


@contextlib.contextmanager
def _pkg_resources_fallback():
    """setuptools >= 81 removeu o pkg_resources, que face_recognition_models ainda importa.

    Só oferece o `resource_filename` durante o import e restaura o estado depois.
    """
    try:
        import pkg_resources  # noqa: F401
        available = True
    except Exception:
        available = False
    if available:
        yield
        return
    missing = object()
    previous = sys.modules.get('pkg_resources', missing)
    shim = types.ModuleType('pkg_resources')

    def resource_filename(package: str, resource: str) -> str:
        spec = importlib.util.find_spec(package)
        base = Path(spec.origin).parent if spec and spec.origin else Path(package)
        return str(base / resource)

    shim.resource_filename = resource_filename  # type: ignore[attr-defined]
    sys.modules['pkg_resources'] = shim
    try:
        yield
    finally:
        if previous is missing:
            sys.modules.pop('pkg_resources', None)
        else:
            sys.modules['pkg_resources'] = previous


def normalize_name(nome: str) -> str:
    cleaned = ' '.join(str(nome or '').split())
    if not cleaned:
        raise ValueError('Informe o nome da pessoa.')
    if len(cleaned) > MAX_NAME:
        raise ValueError(f'Nome longo demais (máximo {MAX_NAME} caracteres).')
    return cleaned


def load_cloud_credentials() -> tuple[str, str]:
    """Lê URL e service key: variáveis de ambiente primeiro, depois o cofre local."""
    url = os.environ.get('SUPABASE_URL', '').strip()
    key = os.environ.get('SUPABASE_SERVICE_KEY', '').strip()
    if not (url and key):
        try:
            from secret_store import read_secrets
            saved = read_secrets().get('supabase') or {}
        except Exception:
            saved = {}
        url = url or str(saved.get('url', '')).strip()
        key = key or str(saved.get('service_key', '')).strip()
    return url.rstrip('/'), key


def save_cloud_credentials(url: str, service_key: str) -> None:
    """Guarda as credenciais no cofre criptografado (DPAPI/keyring)."""
    from secret_store import read_secrets, write_secrets
    url = str(url or '').strip().rstrip('/')
    service_key = str(service_key or '').strip()
    if not url.startswith('https://') or not service_key:
        raise ValueError('Informe a URL https do projeto Supabase e a service key.')
    secrets = read_secrets()
    secrets['supabase'] = {'url': url, 'service_key': service_key}
    write_secrets(secrets)


def load_rgb(source: Any, max_side: int = MAX_SIDE_LIVE) -> tuple[np.ndarray, float]:
    """Decodifica bytes JPEG/PNG ou um caminho; devolve (RGB, fator de redução)."""
    from PIL import Image, ImageOps
    if isinstance(source, (bytes, bytearray)):
        handle: Any = io.BytesIO(bytes(source))
    else:
        path = Path(source)
        if path.stat().st_size > MAX_FILE_BYTES:
            raise ValueError('Imagem grande demais.')
        handle = path
    with Image.open(handle) as image:
        image = ImageOps.exif_transpose(image).convert('RGB')
        scale = 1.0
        longest = max(image.size)
        if longest > max_side:
            scale = max_side / longest
            image = image.resize((max(1, round(image.width * scale)),
                                  max(1, round(image.height * scale))))
        return np.ascontiguousarray(np.asarray(image)), scale


def detect_faces(rgb: np.ndarray) -> list[tuple[tuple[int, int, int, int], np.ndarray]]:
    """Detecta rostos num RGB; retorna caixas (top, right, bottom, left) e vetores."""
    try:
        with _pkg_resources_fallback():
            import face_recognition
    except Exception as exc:
        raise FaceDependencyError(INSTALL_HINT) from exc
    locations = face_recognition.face_locations(rgb)
    encodings = face_recognition.face_encodings(rgb, locations)
    return list(zip(locations, encodings))


class FaceDB:
    def __init__(self, data_dir: Optional[Path] = None, url: Optional[str] = None,
                 service_key: Optional[str] = None, session: Any = None,
                 tolerance: Optional[float] = None) -> None:
        base = Path(data_dir) if data_dir is not None else get_data_dir() / 'faces'
        base.mkdir(parents=True, exist_ok=True)
        self.cache_path = base / 'faces_cache.npz'
        if url is None and service_key is None:
            url, service_key = load_cloud_credentials()
        self._url = (url or '').rstrip('/')
        self._key = service_key or ''
        self._session = session
        self.tolerance = self._resolve_tolerance(tolerance)
        self._lock = threading.RLock()
        self.vecs = np.empty((0, DIM), dtype=float)
        self.nomes = np.array([], dtype=str)
        self.synced = np.array([], dtype=bool)
        self._load_cache()

    # ---------- configuração ----------
    @staticmethod
    def _resolve_tolerance(value: Optional[float]) -> float:
        if value is None:
            try:
                value = float(os.environ.get('ELO_FACE_TOLERANCE', DEFAULT_TOLERANCE))
            except ValueError:
                value = DEFAULT_TOLERANCE
        return min(0.7, max(0.3, float(value)))

    @property
    def configured(self) -> bool:
        return bool(self._url and self._key)

    # ---------- cache local ----------
    def _load_cache(self) -> None:
        try:
            with np.load(self.cache_path, allow_pickle=False) as data:
                vecs = np.asarray(data['vecs'], dtype=float).reshape(-1, DIM)
                nomes = np.asarray(data['nomes'], dtype=str)
                synced = np.asarray(data['synced'], dtype=bool)
            if not len(vecs) == len(nomes) == len(synced):
                raise ValueError('cache inconsistente')
            self.vecs, self.nomes, self.synced = vecs, nomes, synced
        except FileNotFoundError:
            return
        except Exception:
            LOG.warning('Cache facial ilegível; começando vazio.', exc_info=True)

    def _save_cache(self) -> None:
        temporary = self.cache_path.with_suffix('.tmp')
        with open(temporary, 'wb') as handle:
            np.savez(handle, vecs=self.vecs, nomes=self.nomes, synced=self.synced)
        os.replace(temporary, self.cache_path)

    # ---------- detecção (isolada para facilitar testes) ----------
    def _detect(self, rgb: np.ndarray) -> list[tuple[tuple[int, int, int, int], np.ndarray]]:
        return detect_faces(rgb)

    # ---------- consulta ----------
    def people(self) -> dict[str, int]:
        with self._lock:
            names, counts = np.unique(self.nomes, return_counts=True)
            return {str(n): int(c) for n, c in zip(names, counts)}

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                'amostras': int(len(self.nomes)),
                'pessoas': len(set(self.nomes.tolist())),
                'pendentes_nuvem': int((~self.synced).sum()),
                'nuvem_configurada': self.configured,
                'tolerancia': self.tolerance,
            }

    def recognize(self, frame: Any) -> list[dict[str, Any]]:
        """Reconhece rostos de um frame (bytes JPEG/PNG ou caminho). 100% local."""
        rgb, scale = load_rgb(frame, MAX_SIDE_LIVE)
        with self._lock:
            vecs, nomes = self.vecs, self.nomes
        found = []
        for box, encoding in self._detect(rgb):
            original = tuple(int(round(v / scale)) for v in box)
            if len(vecs) == 0:
                found.append({'nome': UNKNOWN, 'distancia': None, 'box': original})
                continue
            distances = np.linalg.norm(vecs - np.asarray(encoding, dtype=float), axis=1)
            best = int(distances.argmin())
            known = float(distances[best]) <= self.tolerance
            found.append({'nome': str(nomes[best]) if known else UNKNOWN,
                          'distancia': round(float(distances[best]), 3),
                          'box': original})
        return found

    # ---------- cadastro e remoção ----------
    def _canonical_name(self, nome: str) -> str:
        key = nome.casefold()
        for existing in self.nomes.tolist():
            if existing.casefold() == key:
                return existing
        return nome

    def register(self, nome: str, images: list[Any], consent: bool = False) -> dict[str, Any]:
        """Cadastra rostos de uma pessoa. Só aceita fotos com exatamente um rosto."""
        if consent is not True:
            raise PermissionError('O cadastro exige o consentimento explícito da pessoa.')
        nome = normalize_name(nome)
        if not images:
            raise ValueError('Nenhuma imagem informada.')
        accepted: list[np.ndarray] = []
        ignored: list[tuple[str, str]] = []
        for item in images:
            label = Path(item).name if isinstance(item, (str, os.PathLike)) else 'frame da câmera'
            try:
                rgb, _ = load_rgb(item, MAX_SIDE_REGISTER)
                found = self._detect(rgb)
            except FaceDependencyError:
                raise
            except Exception:
                ignored.append((label, 'imagem ilegível'))
                continue
            if len(found) != 1:
                ignored.append((label, 'nenhum rosto' if not found else f'{len(found)} rostos'))
                continue
            accepted.append(np.asarray(found[0][1], dtype=float))
        result: dict[str, Any] = {'nome': nome, 'aceitas': len(accepted), 'ignoradas': ignored,
                                  'nuvem': 'nao_configurada'}
        if not accepted:
            return result
        result.update(self.add_embeddings(nome, accepted, consent=True))
        return result

    def add_embeddings(self, nome: str, vectors: Any, consent: bool = False) -> dict[str, Any]:
        """Adiciona vetores já calculados, por exemplo por grupos de fotos."""
        if consent is not True:
            raise PermissionError('O cadastro exige o consentimento explícito da pessoa.')
        nome = normalize_name(nome)
        rows = [np.asarray(v, dtype=float) for v in vectors]
        rows = [v for v in rows if v.shape == (DIM,)]
        if not rows:
            raise ValueError('Nenhum vetor facial válido.')
        result: dict[str, Any] = {'nome': nome, 'aceitas': len(rows), 'nuvem': 'nao_configurada'}
        with self._lock:
            nome = self._canonical_name(nome)
            self.vecs = np.vstack([self.vecs, np.array(rows)])
            self.nomes = np.append(self.nomes, [nome] * len(rows))
            self.synced = np.append(self.synced, [False] * len(rows))
            self._save_cache()
            result['nome'] = nome
            if self.configured:
                try:
                    self._push_pending()
                    result['nuvem'] = 'sincronizado'
                except FaceCloudError as exc:
                    LOG.warning('Cadastro salvo só localmente: %s', exc)
                    result['nuvem'] = 'somente_local'
        return result

    def remove(self, nome: str) -> dict[str, Any]:
        """Esquece uma pessoa. Se a nuvem estiver configurada, apaga lá primeiro."""
        nome = normalize_name(nome)
        key = nome.casefold()
        with self._lock:
            targets = sorted({n for n in self.nomes.tolist() if n.casefold() == key}) or [nome]
            cloud = 'nao_configurada'
            if self.configured:
                for target in targets:
                    self._request('DELETE', 'pessoas', params={'nome': f'eq.{target}'},
                                  headers={'Prefer': 'return=minimal'})
                cloud = 'removido'
            mask = np.array([n.casefold() == key for n in self.nomes.tolist()], dtype=bool)
            removed = int(mask.sum())
            if removed:
                self.vecs, self.nomes, self.synced = self.vecs[~mask], self.nomes[~mask], self.synced[~mask]
                self._save_cache()
            return {'nome': nome, 'removidas': removed, 'nuvem': cloud}

    # ---------- nuvem (Supabase REST) ----------
    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        if not self.configured:
            raise FaceCloudError('Supabase não configurado (veja docs/guias/RECONHECIMENTO-FACIAL.md).')
        headers = {'apikey': self._key, 'Authorization': f'Bearer {self._key}',
                   'Content-Type': 'application/json'}
        headers.update(kwargs.pop('headers', {}))
        client = self._session
        if client is None:
            import requests as client
        try:
            response = client.request(method, f'{self._url}/rest/v1/{path}', headers=headers,
                                      timeout=20, **kwargs)
        except Exception as exc:
            raise FaceCloudError(f'Falha de rede com o Supabase: {type(exc).__name__}') from None
        if response.status_code >= 400:
            raise FaceCloudError(f'Supabase respondeu {response.status_code}: {str(response.text)[:160]}')
        return response

    def _cloud_person_id(self, nome: str) -> str:
        response = self._request(
            'POST', 'pessoas', params={'on_conflict': 'nome'}, json={'nome': nome},
            headers={'Prefer': 'resolution=merge-duplicates,return=representation'})
        return response.json()[0]['id']

    def _push_pending(self) -> int:
        """Envia amostras ainda não sincronizadas. Persiste o progresso a cada pessoa."""
        with self._lock:
            groups: dict[str, list[int]] = {}
            for index, done in enumerate(self.synced.tolist()):
                if not done:
                    groups.setdefault(str(self.nomes[index]), []).append(index)
            sent = 0
            for nome, indexes in groups.items():
                person_id = self._cloud_person_id(nome)
                rows = [{'pessoa_id': person_id, 'embedding': self.vecs[i].tolist()} for i in indexes]
                self._request('POST', 'faces', json=rows, headers={'Prefer': 'return=minimal'})
                self.synced[indexes] = True
                self._save_cache()
                sent += len(indexes)
            return sent

    def _pull_all(self) -> tuple[np.ndarray, np.ndarray]:
        import json as _json
        vecs: list[list[float]] = []
        nomes: list[str] = []
        offset = 0
        while True:
            rows = self._request('GET', 'faces', params={
                'select': 'embedding,pessoas(nome)', 'order': 'criado_em.asc,id.asc',
                'limit': PAGE_SIZE, 'offset': offset}).json()
            for row in rows:
                embedding = row.get('embedding')
                if isinstance(embedding, str):
                    embedding = _json.loads(embedding)
                person = (row.get('pessoas') or {}).get('nome')
                if person and embedding and len(embedding) == DIM:
                    vecs.append([float(v) for v in embedding])
                    nomes.append(str(person))
            if len(rows) < PAGE_SIZE:
                break
            offset += PAGE_SIZE
        return np.array(vecs, dtype=float).reshape(-1, DIM), np.array(nomes, dtype=str)

    def sync(self) -> int:
        """Envia o que está pendente e refaz o cache local a partir da nuvem."""
        with self._lock:
            self._push_pending()
            vecs, nomes = self._pull_all()
            self.vecs, self.nomes = vecs, nomes
            self.synced = np.ones(len(nomes), dtype=bool)
            self._save_cache()
            return int(len(nomes))


def main(argv: Optional[list[str]] = None) -> int:
    import argparse
    import getpass
    parser = argparse.ArgumentParser(description='Banco facial do ULTRON')
    sub = parser.add_subparsers(dest='cmd', required=True)
    sub.add_parser('configurar', help='guarda URL e service key do Supabase no cofre local')
    sub.add_parser('sincronizar', help='sincroniza o cache local com o Supabase')
    sub.add_parser('listar', help='lista pessoas e quantidade de amostras')
    add = sub.add_parser('cadastrar', help='cadastra fotos de uma pessoa')
    add.add_argument('nome')
    add.add_argument('fotos', nargs='+')
    add.add_argument('--consentimento', action='store_true',
                     help='confirma que a pessoa autorizou guardar o rosto')
    drop = sub.add_parser('remover', help='esquece uma pessoa')
    drop.add_argument('nome')
    args = parser.parse_args(argv)
    if args.cmd == 'configurar':
        save_cloud_credentials(input('URL do projeto Supabase: '), getpass.getpass('Service key: '))
        print('Credenciais guardadas no cofre local.')
        return 0
    db = FaceDB()
    if args.cmd == 'sincronizar':
        print(f'{db.sync()} amostras sincronizadas.')
    elif args.cmd == 'listar':
        for person, count in db.people().items():
            print(f'{person}: {count}')
        print(db.status())
    elif args.cmd == 'cadastrar':
        print(db.register(args.nome, args.fotos, consent=args.consentimento))
    elif args.cmd == 'remover':
        print(db.remove(args.nome))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
