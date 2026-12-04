"""Required buyer-facing resources must survive the real frontend build."""
import hashlib
from io import BytesIO
import struct
import unittest
from pathlib import Path

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
REQUIRED = (
    "elo-bust-reference.png", "jinx-bust-reference.png",
    "elo-waves-bg.png", "jinx-waves-bg.png",
    "favicon.ico",
    "sounds/morph_face_custom.mp3", "sounds/morph_reset_custom.mp3",
    "sounds/exec_affirmation.mp3", "sounds/exec_confirm.mp3",
    "sounds/exec_click.mp3", "sounds/hud_load.mp3", "sounds/hud_hint.mp3",
)


class CommercialAssetsTests(unittest.TestCase):
    def test_faces_and_sound_effects_have_real_media_payloads(self):
        for relative in REQUIRED:
            with self.subTest(resource=relative):
                path = FRONTEND / "public" / relative
                self.assertTrue(path.is_file(), f"Missing interface resource: {relative}")
                raw = path.read_bytes()
                self.assertGreater(len(raw), 128, "Empty or placeholder media")
                if path.suffix == ".png":
                    with Image.open(path) as image:
                        self.assertEqual(image.format, "PNG")
                        self.assertGreater(min(image.size), 100)
                        image.verify()
                elif path.suffix == ".ico":
                    self._assert_valid_windows_ico(raw)
                else:
                    self.assertTrue(raw.startswith(b"ID3") or
                                    (raw[0] == 255 and raw[1] & 224 == 224),
                                    "Not an MP3 payload")

    def _assert_valid_windows_ico(self, raw: bytes):
        reserved, ico_type, count = struct.unpack("<HHH", raw[:6])
        self.assertEqual((reserved, ico_type), (0, 1))
        self.assertGreaterEqual(count, 4)
        offset = 6
        found_256 = False
        for _ in range(count):
            w, h, _, _, planes, bitcount, size, img_offset = struct.unpack("<BBBBHHII", raw[offset:offset + 16])
            dim_w = 256 if w == 0 else w
            dim_h = 256 if h == 0 else h
            self.assertEqual(dim_w, dim_h, "Windows PE/Shell icons must have square frames")
            self.assertEqual(bitcount, 32)
            self.assertLessEqual(img_offset + size, len(raw))
            payload = raw[img_offset:img_offset + size]
            if payload.startswith(b"\x89PNG\r\n\x1a\n"):
                self.assertIn(planes, (0, 1))
                with Image.open(BytesIO(payload)) as frame:
                    self.assertEqual(frame.size, (dim_w, dim_h))
                    frame.verify()
            else:
                self.assertEqual(planes, 1)
            if dim_w == 256:
                found_256 = True
            offset += 16
        self.assertTrue(found_256, "Windows ICO must include a 256x256 jumbo frame")

    def test_executable_icon_has_square_windows_pe_frames(self):
        ico_path = ROOT / "ultron.ico"
        self.assertTrue(ico_path.is_file(), "Missing root ultron.ico for executable build")
        self._assert_valid_windows_ico(ico_path.read_bytes())

    def test_production_build_uses_ultron_and_jinx_icons_without_startup_tutorial(self):
        for folder, count in (("ultron-icons", 11), ("jinx-icons", 10)):
            files = sorted((FRONTEND / "dist" / folder).glob("*.ico"))
            self.assertEqual(len(files), count)
            for icon in files:
                with self.subTest(icon=icon.name, collection=folder):
                    self._assert_valid_windows_ico(icon.read_bytes())
        dist = FRONTEND / "dist"
        self.assertEqual((dist / "favicon.ico").read_bytes(), (dist / "ultron-icons/04.ico").read_bytes())
        self.assertEqual((ROOT / "ultron.ico").read_bytes(), (dist / "ultron-icons/04.ico").read_bytes())
        for name in ("elo-icon.png", "elo_onboarding_boas_vindas.mp3", "Gravacao_Tutorial_Google_Gemini_Blur.mp4"):
            self.assertFalse((dist / name).exists(), name)
        html = (dist / "index.html").read_text(encoding="utf-8")
        self.assertIn("<title>ULTRON Neural</title>", html)
        self.assertNotIn('id="onboarding-modal"', html)

    def test_production_build_delivers_media_without_byte_changes(self):
        for relative in REQUIRED:
            with self.subTest(resource=relative):
                source = FRONTEND / "public" / relative
                built = FRONTEND / "dist" / relative
                self.assertTrue(source.is_file(), f"Missing source resource: {relative}")
                self.assertTrue(built.is_file(), f"Build dropped interface resource: {relative}")
                self.assertEqual(hashlib.sha256(source.read_bytes()).digest(),
                                 hashlib.sha256(built.read_bytes()).digest())


if __name__ == "__main__":
    unittest.main()
