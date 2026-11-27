"""Capture the active Windows desktop for the local ULTRON gateway."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from PIL import ImageGrab

with ImageGrab.grab(all_screens=True) as frame:
    frame.thumbnail((1600, 1000))
    frame.convert("RGB").save(sys.stdout.buffer, "JPEG", quality=72, optimize=True)
