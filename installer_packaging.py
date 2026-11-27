"""Geração local do instalador da cópia em execução do ULTRON."""
import datetime
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import uuid


def locate_compiler():
    if os.name != 'nt':
        return None
    for var in ('LOCALAPPDATA', 'ProgramFiles(x86)', 'ProgramFiles'):
        base = os.environ.get(var)
        if not base:
            continue
        parent = Path(base) / 'Programs' if var == 'LOCALAPPDATA' else Path(base)
        for name in ('Inno Setup 6', 'Inno Setup 7'):
            path = parent/name/'ISCC.exe'
            if path.is_file():
                return path
    return shutil.which('ISCC.exe')


class InstallerJob:
    def __init__(self, root, *, build_from_source=False):
        self.root = root.resolve()
        self.build_from_source = build_from_source
        self.output = self.root/'instaladores'
        self._lock = threading.Lock()
        self._state = {'ok': True, 'state': 'idle'}
        self._worker = None

    def status(self):
        with self._lock:
            return dict(self._state)

    def start(self):
        with self._lock:
            if self._state['state'] == 'running':
                return dict(self._state)
            compiler = locate_compiler()
            template = self.root/'packaging'/'ultron.iss'
            if not compiler:
                return self._error('O compilador ISCC.exe não foi encontrado. Instale o Inno Setup para gerar o pacote.')
            if not template.is_file() or not template.resolve().is_relative_to(self.root):
                return self._error('O modelo do instalador não foi encontrado.')
            if not self.output.resolve().is_relative_to(self.root):
                return self._error('A pasta de saída precisa estar dentro da instalação.')
            try:
                self.output.mkdir(exist_ok=True)
            except OSError:
                return self._error('Não foi possível criar a pasta de instaladores.')
            self._state = {'ok': True, 'state': 'running'}
            self._worker = threading.Thread(target=self._compile,args=(compiler,template),daemon=True)
            self._worker.start()
            return dict(self._state)

    def _error(self, error):
        self._state = {'ok': False, 'state': 'error', 'error': error}
        return dict(self._state)

    def _compile(self, compiler, template):
        stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
        name = f'Instalar_ULTRON_Neural-{stamp}-{uuid.uuid4().hex[:6]}'
        log = self.output/(name+'.log')
        try:
            with tempfile.TemporaryDirectory(prefix='ultron-build-',dir=self.output) as temporary:
                draft = Path(temporary)
                env = {**os.environ, 'TEMP':temporary, 'TMP':temporary}
                with log.open('wb') as output:
                    if self.build_from_source:
                        build = subprocess.run(
                            ['powershell.exe', '-NoProfile', '-NonInteractive', '-File',
                             str(self.root/'GERAR-ULTRON.ps1')],
                            cwd=self.root, env=env, stdout=output, stderr=subprocess.STDOUT,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
                            timeout=1800, check=False,
                        )
                        release = self.root/'dist'/'ULTRON'
                        template = release/'packaging'/'ultron.iss'
                        if (build.returncode != 0 or not (release/'ULTRON.exe').is_file()
                                or not template.is_file() or not template.resolve().is_relative_to(self.root)):
                            with self._lock:
                                self._error(f'O build do ULTRON falhou. Consulte o log {log.name} na pasta de instaladores.')
                            return
                    result = subprocess.run(
                        [str(compiler),f'/O{draft}',f'/F{name}',str(template)],
                        cwd=self.root, env=env, stdout=output, stderr=subprocess.STDOUT,
                        creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0), timeout=1800,
                        check=False,
                    )
                artifact = draft/(name+'.exe')
                if result.returncode != 0 or not artifact.is_file():
                    with self._lock:
                        self._error(f'O Inno Setup falhou. Consulte o log {log.name} na pasta de instaladores.')
                    return
                published = self.output/artifact.name
                artifact.rename(published)
                completed = {'ok': True,'state':'done','name':published.name,'path':str(published),
                             'size_bytes':published.stat().st_size}
            with self._lock:
                self._state = completed
        except (OSError, subprocess.TimeoutExpired):
            with self._lock:
                self._error(f'Não foi possível concluir o pacote. Consulte {log.name}, se disponível.')

    def open_folder(self):
        if os.name != 'nt' or not self.output.is_dir() or not self.output.resolve().is_relative_to(self.root):
            return {'ok':False,'error':'A pasta de instaladores ainda não está disponível.'}
        try:
            os.startfile(self.output)
        except OSError:
            return {'ok':False,'error':'Não foi possível abrir a pasta de instaladores.'}
        return {'ok':True}


_frozen = getattr(sys, 'frozen', False)
_root = Path(sys.executable).parent if _frozen else Path(__file__).resolve().parent
installer_job = InstallerJob(_root, build_from_source=not _frozen)
