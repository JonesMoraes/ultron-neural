"""Windows junction fallback for real link-escape fixtures, never production."""
import os
from pathlib import Path
import subprocess

def directory_link(link: Path, target: Path, fixture_root: Path):
    root=fixture_root.resolve()
    if not link.parent.resolve().is_relative_to(root) or not target.resolve().is_relative_to(root):
        raise ValueError('Link fixtures must stay inside their temporary root')
    try:
        link.symlink_to(target,target_is_directory=True)
        return
    except OSError:
        if os.name!='nt':raise
    quote=lambda path:"'"+str(path).replace("'","''")+"'"
    result=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',
        'New-Item -ItemType Junction -Path '+quote(link)+' -Target '+quote(target)+' -ErrorAction Stop | Out-Null'],
        capture_output=True,timeout=10)
    if result.returncode or not link.is_junction():
        raise OSError('Temporary junction unavailable')
