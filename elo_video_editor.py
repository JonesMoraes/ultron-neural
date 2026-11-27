"""Local MP4 clip extraction with a fixed FFmpeg command and atomic output."""
from __future__ import annotations

import os
from pathlib import Path, PureWindowsPath
import re
import subprocess
import tempfile

_FORMATS = "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,mpegts,mpeg,flv"


def parse_timestamp(value: str) -> float:
    parts = value.strip().replace(",", ".").split(":")
    if not 1 <= len(parts) <= 3 or not re.fullmatch(r"[0-9]{1,8}(?:\.[0-9]{1,3})?", parts[-1]):
        raise ValueError("Use segundos ou um horário como 01:25.500.")
    if any(not re.fullmatch(r"[0-9]{1,6}", part) for part in parts[:-1]):
        raise ValueError("Use segundos ou um horário como 01:25.500.")
    seconds = float(parts[-1])
    if (len(parts) > 1 and seconds >= 60) or (len(parts) == 3 and int(parts[-2]) >= 60):
        raise ValueError("Minutos e segundos no formato de horário devem ser menores que 60.")
    return seconds + sum(int(part) * 60 ** index for index, part in enumerate(reversed(parts[:-1]), 1))


def clip_filename(source: Path, output_name: str) -> str:
    name = output_name.strip() or f"{source.stem[:180]}_corte"
    if name.lower().endswith(".mp4"):
        name = name[:-4]
    if not name or len(name) > 200 or name in (".", "..") or re.search(r'[<>:"/\\|?*\x00-\x1f]', name):
        raise ValueError("Informe somente um nome de arquivo MP4, sem diretórios.")
    if name.endswith((".", " ")) or PureWindowsPath(name).is_reserved():
        raise ValueError("O nome do arquivo MP4 é inválido.")
    return f"{name}.mp4"


def _inspect_duration(ffmpeg: str, path: Path) -> float:
    # FFmpeg prints the container metadata before complaining that no output was supplied.
    probe = subprocess.run(
        [ffmpeg, "-hide_banner", "-nostdin", "-protocol_whitelist", "file",
         "-format_whitelist", _FORMATS, "-i", str(path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=5, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    match = re.search(r"(?m)^\s*Duration:\s*([0-9]+:[0-9]{2}:[0-9]{2}\.[0-9]+)", probe.stderr)
    if not match or not re.search(r"(?m)^\s*Stream #0:.*?Video:.*$", probe.stderr):
        raise ValueError("Não foi possível ler a duração ou o vídeo do arquivo.")
    return parse_timestamp(match.group(1))


def trim_clip(source: Path, output: Path, start: float, end: float) -> float:
    from imageio_ffmpeg import get_ffmpeg_exe

    ffmpeg = get_ffmpeg_exe()
    duration = _inspect_duration(ffmpeg, source)
    if not 0 <= start < end <= duration + .01 or start >= duration:
        raise ValueError("O início deve vir antes do fim, e o intervalo deve estar dentro do vídeo.")
    requested_duration = end - start
    with tempfile.TemporaryDirectory(dir=source.parent) as work:
        pending = Path(work) / "clip.mp4"
        subprocess.run(
            [ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-xerror",
             "-protocol_whitelist", "file", "-format_whitelist", _FORMATS,
             "-ss", f"{start:.3f}", "-i", str(source), "-t", f"{requested_duration:.3f}",
             "-map", "0:V:0", "-map", "0:a:0?", "-map_metadata", "-1", "-map_chapters", "-1",
             "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-c:v", "libx264", "-preset", "veryfast",
             "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart", str(pending)],
            capture_output=True, check=True, timeout=40,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        actual_duration = _inspect_duration(ffmpeg, pending)
        if actual_duration <= 0:
            raise ValueError("O intervalo não produziu um vídeo válido.")
        os.link(pending, output)
    return actual_duration
