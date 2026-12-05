# -*- mode: python ; coding: utf-8 -*-
import os
from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules, get_package_paths

_spec_dir = Path(SPECPATH).resolve() if 'SPECPATH' in globals() else Path.cwd().resolve()
_local_icon = (_spec_dir / 'ultron.ico').resolve()
_icon_path = str(_local_icon) if os.name == 'nt' and _local_icon.is_file() else None

_installed_assets = _spec_dir

datas = [
    (str(_installed_assets / 'ultron.ico'), '.'),
    (str(_installed_assets / 'voices.json'), '.'),
    (str(_installed_assets / 'ultron_version.json'), '.'),
    (str(_installed_assets / 'projection_catalog.json'), '.'),
    (str(_installed_assets / 'ULTRON_SOUL.md'), '.'),
    (str(_installed_assets / 'JINX_SOUL.md'), '.'),
    (str(_installed_assets / 'musicas'), 'musicas'),
    (str(_installed_assets / 'tools'), 'tools'),
    (str(_installed_assets / 'frontend' / 'dist'), 'frontend/dist'),
]
if (_installed_assets / 'dist_packages').is_dir():
    datas.append((str(_installed_assets / 'dist_packages'), 'dist_packages'))
if (_spec_dir / 'CADERNO_DO_ELO').is_dir():
    datas.append((str(_spec_dir / 'CADERNO_DO_ELO'), 'CADERNO_DO_ELO'))
binaries = []
_ffmpeg_package = Path(get_package_paths('imageio_ffmpeg')[1])
binaries += [(str(path), 'imageio_ffmpeg/binaries')
             for path in (_ffmpeg_package / 'binaries').glob('ffmpeg*') if path.is_file()]
hiddenimports = [
    'elo_updater',
    'elo_google_bridge',
    'win32crypt',
    'uvicorn.logging',
    'uvicorn.loops',
    'uvicorn.loops.auto',
    'uvicorn.protocols',
    'uvicorn.protocols.http',
    'uvicorn.protocols.http.auto',
    'uvicorn.protocols.websockets',
    'uvicorn.protocols.websockets.auto',
    'uvicorn.lifespan',
    'uvicorn.lifespan.on',
    'office_extractor',
    'elo_doctor',
    'elo_manual',
    'elo_agenda',
    'elo_preference_cards',
    'elo_process_watchdog',
    'elo_quota_sentinel',
    'elo_subagent_engine',
    'weather_agent',
    'met_weather',
    'mcp_presets',
    'mcp_runtime',
]

for pkg in ['google.genai', 'websockets', 'duckduckgo_search', 'ddgs', 'requests', 'primp', 'mcp_types', 'anyio', 'starlette', 'uvicorn', 'fitz', 'pymupdf', 'pypdf', 'pypdfium2', 'PIL', 'psutil', 'docx', 'pptx', 'youtube_transcript_api', 'openpyxl', 'et_xmlfile', 'lxml', 'certifi', 'tzdata']:
    try:
        if pkg == 'google.genai':
            hiddenimports += collect_submodules(
                'google.genai',
                filter=lambda name: name != 'google.genai.tests' and not name.startswith('google.genai.tests.') and name != 'google.genai._test_api_client',
            )
            datas += collect_data_files('google.genai')
            continue
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception as e:
        print(f"Warning collecting {pkg}: {e}")

hiddenimports += collect_submodules(
    'mcp',
    filter=lambda name: name != 'mcp.cli' and not name.startswith('mcp.cli.'),
)
datas += collect_data_files('mcp')

a = Analysis(
    [str(_spec_dir / 'elo_desktop_app.py')],
    pathex=[str(_spec_dir)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'tkinter', 'unittest', 'test',
        'torch', 'torchvision', 'torchaudio',
        'transformers', 'scipy', 'pandas',
        'pyarrow', 'bitsandbytes', 'accelerate', 'peft',
    ],
    noarchive=False,
    optimize=0,
)

def _keep_runtime_toc_entry(entry):
    dest = str(entry[0]).replace('\\', '/').lower()
    src = str(entry[1]).replace('\\', '/').lower()
    if 'mupdf-devel' in dest or 'mupdf-devel' in src:
        return False
    if dest.endswith(('.h', '.hpp', '.lib', '.pdb')) and 'pymupdf' in dest:
        return False
    return True

a.datas = [entry for entry in a.datas if _keep_runtime_toc_entry(entry)]
a.binaries = [entry for entry in a.binaries if _keep_runtime_toc_entry(entry)]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='ULTRON',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=_icon_path,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='ULTRON',
)
