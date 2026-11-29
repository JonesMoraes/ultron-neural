"""Checkpoints Git isolados para rollback de arquivos autorizados."""
from __future__ import annotations
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from commercial_paths import get_data_dir

MAX_HISTORY = 50
_REF_PREFIX = 'refs/checkpoints/'


def _repo() -> Path:
    path = get_data_dir() / 'checkpoints' / 'repo'
    path.mkdir(parents=True, exist_ok=True)
    if not (path / '.git').exists():
        subprocess.run(['git', 'init', '--quiet', str(path)], check=True, capture_output=True)
    subprocess.run(['git', '-C', str(path), 'config', 'user.name', 'ULTRON Checkpoints'], check=True, capture_output=True)
    subprocess.run(['git', '-C', str(path), 'config', 'user.email', 'ultron-local@localhost'], check=True, capture_output=True)
    return path


def _git(repo: Path, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(['git', '-C', str(repo), *args], check=True, capture_output=True, env=env)


def _allowed(path: str | Path) -> Path:
    from tool_policy import authorize_path
    return authorize_path(Path(path).expanduser().resolve())


def _key(path: Path) -> str:
    return hashlib.sha256(str(path).casefold().encode('utf-8')).hexdigest()


def _refs(repo: Path) -> list[tuple[str, str]]:
    output = _git(repo, 'for-each-ref', '--sort=-creatordate', '--format=%(refname) %(objectname)', _REF_PREFIX).stdout.decode('utf-8')
    return [tuple(row.split(' ', 1)) for row in output.splitlines() if ' ' in row]


def create_checkpoint(paths: list[str], reason: str = 'before-change') -> str:
    repo = _repo()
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

    temp_index = Path(tempfile.gettempdir()) / f'ultron-checkpoint-index-{uuid.uuid4().hex}'
    stage = repo / f'.stage-{uuid.uuid4().hex}'
    stage.mkdir()
    try:
        for relative, data in snapshot_files.items():
            target = stage / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        (stage / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
        env = dict(os.environ, GIT_INDEX_FILE=str(temp_index))
        _git(repo, 'read-tree', '--empty', env=env)
        add_env = dict(env, GIT_WORK_TREE=str(stage))
        _git(repo, 'add', '--all', '--', '.', env=add_env)
        tree = _git(repo, 'write-tree', env=env).stdout.decode().strip()
        message = f"{str(reason or 'before-change').replace(chr(10), ' ')[:100]} [{uuid.uuid4().hex[:8]}]"
        commit = _git(repo, 'commit-tree', tree, '-m', message).stdout.decode().strip()
        short = commit[:12]
        _git(repo, 'update-ref', _REF_PREFIX + short, commit)
        _prune_refs(repo)
        return short
    finally:
        shutil.rmtree(stage, ignore_errors=True)
        temp_index.unlink(missing_ok=True)


def _prune_refs(repo: Path) -> None:
    refs = _refs(repo)
    for ref, _commit in refs[MAX_HISTORY:]:
        _git(repo, 'update-ref', '-d', ref)


def list_checkpoints(limit: int = MAX_HISTORY) -> list[dict[str, str]]:
    repo = _repo()
    count = max(1, min(int(limit), MAX_HISTORY))
    result: list[dict[str, str]] = []
    for ref, commit in _refs(repo)[:count]:
        subject = _git(repo, 'show', '-s', '--format=%s', commit).stdout.decode('utf-8').strip()
        result.append({'id': ref.rsplit('/', 1)[-1], 'reason': subject})
    return result


def rollback_checkpoint(checkpoint_id: str) -> str:
    repo = _repo()
    ident = str(checkpoint_id or '').strip()
    refs = dict((ref.rsplit('/', 1)[-1], commit) for ref, commit in _refs(repo))
    if ident not in refs:
        raise ValueError('Checkpoint não encontrado no histórico recente.')
    commit = refs[ident]
    manifest = json.loads(_git(repo, 'show', f'{commit}:manifest.json').stdout)
    create_checkpoint([item['path'] for item in manifest.values()], 'before-rollback')
    for key, item in manifest.items():
        target = _allowed(item['path'])
        if not item['exists']:
            if target.is_file():
                target.unlink()
            continue
        data = _git(repo, 'show', f'{commit}:files/{key}').stdout
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return f'Rollback aplicado para {len(manifest)} arquivo(s).'
