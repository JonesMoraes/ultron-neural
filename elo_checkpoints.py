"""Checkpoints Git isolados para rollback de arquivos autorizados."""
from __future__ import annotations
import hashlib
import json
import os
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from commercial_paths import get_data_dir

MAX_HISTORY = 50
_REF_PREFIX = 'refs/checkpoints/'
_ORDERED_REF_PREFIX = _REF_PREFIX + 'ordered/'
_REPOSITORY_GIT_ENV = {
    'GIT_ALTERNATE_OBJECT_DIRECTORIES', 'GIT_COMMON_DIR', 'GIT_CONFIG',
    'GIT_CONFIG_COUNT', 'GIT_CONFIG_PARAMETERS', 'GIT_DIR', 'GIT_GRAFT_FILE',
    'GIT_IMPLICIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_NO_REPLACE_OBJECTS',
    'GIT_OBJECT_DIRECTORY', 'GIT_PREFIX', 'GIT_REPLACE_REF_BASE',
    'GIT_SHALLOW_FILE', 'GIT_WORK_TREE',
}


def _repo() -> Path:
    path = get_data_dir() / 'checkpoints' / 'repo'
    path.mkdir(parents=True, exist_ok=True)
    if not (path / '.git').exists():
        _git(path, 'init', '--quiet')
    return path


def _git(repo: Path, *args: str, index: Path | None = None, data: bytes | None = None) -> subprocess.CompletedProcess:
    # Checkpoint Git commands operate on their own repository and index.
    env = {key: value for key, value in os.environ.items() if key not in _REPOSITORY_GIT_ENV}
    if index is not None:
        env['GIT_INDEX_FILE'] = str(index)
    # stdin fechado quando não há dados: impede que o Git herde e aguarde o stdin do processo pai.
    stdin_kwargs = {'input': data} if data is not None else {'stdin': subprocess.DEVNULL}
    return subprocess.run(['git', '-C', str(repo), *args], check=True, capture_output=True, env=env, timeout=60, **stdin_kwargs)


def _allowed(path: str | Path) -> Path:
    from tool_policy import authorize_path
    return authorize_path(Path(path).expanduser().resolve())


def _key(path: Path) -> str:
    return hashlib.sha256(str(path).encode('utf-8')).hexdigest()


def _refs(repo: Path) -> list[tuple[str, str, str]]:
    output = _git(
        repo, 'for-each-ref', '--sort=-creatordate',
        '--format=%(refname)%09%(objectname)%09%(subject)', _REF_PREFIX,
    ).stdout.decode('utf-8')
    refs = []
    for row in output.split('\n'):
        if row:
            ref, commit, subject = row.split('\t', 2)
            refs.append((ref, commit, subject.strip()))
    ordered = sorted((entry for entry in refs if entry[0].startswith(_ORDERED_REF_PREFIX)), reverse=True)
    legacy = [entry for entry in refs if not entry[0].startswith(_ORDERED_REF_PREFIX)]
    return ordered + legacy


def create_checkpoint(paths: list[str], reason: str = 'before-change') -> str:
    manifest: dict[str, dict[str, str | bool]] = {}
    snapshot_files: dict[str, bytes] = {}
    for raw in paths:
        source = _allowed(raw)
        if source.is_file() or not source.exists():
            ident = _key(source)
            manifest[ident] = {'path': str(source), 'exists': source.is_file()}
            if source.is_file():
                snapshot_files[f'files/{ident}'] = source.read_bytes()
    if not manifest:
        raise ValueError('Nenhum arquivo existente e autorizado para checkpoint.')

    repo = _repo()
    temp_index = Path(tempfile.gettempdir()) / f'ultron-checkpoint-index-{uuid.uuid4().hex}'
    snapshot_files['manifest.json'] = json.dumps(manifest, ensure_ascii=False, indent=2).encode('utf-8')
    try:
        index_entries = []
        for relative, data in snapshot_files.items():
            blob = _git(repo, 'hash-object', '-w', '--no-filters', '--stdin', data=data).stdout.decode().strip()
            index_entries.append(f'100644 {blob}\t{relative}\n')
        _git(repo, 'update-index', '--index-info', index=temp_index, data=''.join(index_entries).encode('ascii'))
        tree = _git(repo, 'write-tree', index=temp_index).stdout.decode().strip()
        message = f"{str(reason or 'before-change').replace(chr(10), ' ')[:100]} [{uuid.uuid4().hex[:8]}]"
        commit = _git(
            repo, '-c', 'user.name=ULTRON Checkpoints', '-c', 'user.email=ultron-local@localhost',
            'commit-tree', tree, '-m', message,
        ).stdout.decode().strip()
        short = commit[:12]
        ref = f'{_ORDERED_REF_PREFIX}{time.time_ns():020d}/{short}'
        _git(repo, 'update-ref', ref, commit)
        _prune_refs(repo)
        return short
    finally:
        temp_index.unlink(missing_ok=True)


def _prune_refs(repo: Path) -> None:
    refs = _refs(repo)
    for ref, _commit, _subject in refs[MAX_HISTORY:]:
        _git(repo, 'update-ref', '-d', ref)


def list_checkpoints(limit: int = MAX_HISTORY) -> list[dict[str, str]]:
    repo = _repo()
    count = max(1, min(int(limit), MAX_HISTORY))
    return [
        {'id': ref.rsplit('/', 1)[-1], 'reason': subject}
        for ref, _commit, subject in _refs(repo)[:count]
    ]


def rollback_checkpoint(checkpoint_id: str) -> str:
    repo = _repo()
    ident = str(checkpoint_id or '').strip()
    refs = {ref.rsplit('/', 1)[-1]: commit for ref, commit, _subject in _refs(repo)}
    if ident not in refs:
        raise ValueError('Checkpoint não encontrado no histórico recente.')
    commit = refs[ident]
    manifest = json.loads(_git(repo, 'cat-file', 'blob', f'{commit}:manifest.json').stdout)
    # Read every blob before creating the backup or writing any restored file.
    restored = [
        (_allowed(item['path']), _git(repo, 'cat-file', 'blob', f'{commit}:files/{key}').stdout
         if item['exists'] else None)
        for key, item in manifest.items()
    ]
    create_checkpoint([item['path'] for item in manifest.values()], 'before-rollback')
    for target, data in restored:
        if data is None:
            if target.is_file():
                target.unlink()
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return f'Rollback aplicado para {len(manifest)} arquivo(s).'
