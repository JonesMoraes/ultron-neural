import importlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

APP = Path(os.environ.get("ELO_TEST_ROOT", str(Path(__file__).resolve().parents[1])))
sys.path.insert(0, str(APP))


def _make_png_bytes(width: int = 640, height: int = 480, color: tuple[int, int, int] = (210, 80, 45)) -> bytes:
    img = Image.new("RGB", (width, height), color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


class _FakeHTTPResp:
    def __init__(self, body: bytes, content_type: str = "application/json", status: int = 200):
        self._body = body
        self.status = status
        self.headers = {"Content-Type": content_type}

    def read(self, n: int = -1) -> bytes:
        if n is None or n < 0:
            return self._body
        return self._body[:n]

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class ImageCurationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="elo-img-test-")
        self.data = Path(self.temp.name) / "data"
        self.data.mkdir(parents=True, exist_ok=True)
        self.env = patch.dict(os.environ, {"ELO_DATA_DIR": str(self.data)}, clear=False)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.addCleanup(self.temp.cleanup)

        import elo_config
        import elo_tools

        importlib.reload(elo_config)
        importlib.reload(elo_tools)
        self.config = elo_config
        self.tools = elo_tools
        self.enterContext(patch.object(self.tools, "_create_ddgs_client", return_value=None))
        self.config.save_config({"permissions": {"internet": True}})
        self.projected: list[dict] = []
        self.tools.set_image_hud_callback(self.projected.append)
        self.addCleanup(self.tools.set_image_hud_callback, None)

    def test_nasa_mars_skips_child_event_photo_and_selects_real_planet(self):
        nasa_payload = {
            "collection": {
                "items": [
                    {
                        "data": [
                            {
                                "title": "Child smiling at Mars STEM outreach event booth",
                                "description": "A young student visits the Mars exhibit with kids in the classroom.",
                                "keywords": ["students", "outreach", "children", "Mars"],
                            }
                        ],
                        "links": [{"href": "https://images-assets.nasa.gov/image/child_event/child_event~orig.jpg"}],
                    },
                    {
                        "data": [
                            {
                                "title": "Mars Planet Globe - Valles Marineris Hemisphere",
                                "description": "Global mosaic view of the planet Mars captured by Viking Orbiter at JPL.",
                                "keywords": ["Mars", "Planet", "Globe", "Valles Marineris"],
                            }
                        ],
                        "links": [{"href": "https://images-assets.nasa.gov/image/PIA00407/PIA00407~orig.jpg"}],
                    },
                ]
            }
        }
        good_png = _make_png_bytes(640, 480)

        def fake_urlopen(req, timeout=5):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            if "images-api.nasa.gov" in url:
                return _FakeHTTPResp(json.dumps(nasa_payload).encode("utf-8"), "application/json")
            if "PIA00407" in url or "child_event" in url:
                return _FakeHTTPResp(good_png, "image/png")
            return _FakeHTTPResp(b"{}", "application/json")

        self.config.add_api_key("AIzaSyFakeVisionTestKey12345678", label="Test", make_active=True, status="available")
        vision_calls = []

        def fake_vision(query, batch):
            vision_calls.append([c["image_url"] for c in batch])
            for idx, item in enumerate(batch):
                if "PIA00407" in item["image_url"]:
                    return {
                        "best_index": idx,
                        "evaluations": [{"index": idx, "approved": True, "reason": "Planeta Marte real no espaco"}],
                    }
            return {"best_index": 0, "evaluations": [{"index": 0, "approved": True, "reason": "ok"}]}

        with patch("urllib.request.urlopen", side_effect=fake_urlopen), \
             patch.object(self.tools, "_verify_image_candidates_with_vision", side_effect=fake_vision):
            out = self.tools.search_and_project_image("me mostra uma foto de Marte")

        self.assertEqual(len(self.projected), 1)
        self.assertEqual(
            self.projected[0]["image_url"],
            "https://images-assets.nasa.gov/image/PIA00407/PIA00407~orig.jpg",
        )
        self.assertNotIn("child_event", self.projected[0]["image_url"])
        self.assertGreaterEqual(len(vision_calls), 1)
        self.assertIn("PIA00407", out)

    def test_visual_verification_rejects_unrelated_candidate_and_picks_approved(self):
        bing_html = (
            'm="{&quot;murl&quot;:&quot;https://cdn.example.com/wrong-person.jpg&quot;,&quot;desc&quot;:&quot;Ferrari SF90 evento&quot;,&quot;purl&quot;:&quot;https://unsplash.com/photos/1&quot;}" '
            'm="{&quot;murl&quot;:&quot;https://cdn.example.com/real-ferrari.jpg&quot;,&quot;desc&quot;:&quot;Ferrari SF90 Stradale vermelho&quot;,&quot;purl&quot;:&quot;https://pexels.com/photo/2&quot;}"'
        )
        good_png = _make_png_bytes(800, 600)

        def fake_urlopen(req, timeout=5):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            if "bing.com/images" in url:
                return _FakeHTTPResp(bing_html.encode("utf-8"), "text/html")
            if "wikipedia.org" in url:
                return _FakeHTTPResp(b'{"query":{"pages":{}}}', "application/json")
            if url.endswith(".jpg"):
                return _FakeHTTPResp(good_png, "image/png")
            return _FakeHTTPResp(b"{}", "application/json")

        self.config.add_api_key("AIzaSyFakeVisionTestKey12345678", label="Test", make_active=True, status="available")

        def fake_vision(query, batch):
            urls = [b["image_url"] for b in batch]
            wrong_idx = urls.index("https://cdn.example.com/wrong-person.jpg")
            real_idx = urls.index("https://cdn.example.com/real-ferrari.jpg")
            return {
                "best_index": real_idx,
                "evaluations": [
                    {"index": wrong_idx, "approved": False, "reason": "Mostra pessoa aleatoria em vez do carro"},
                    {"index": real_idx, "approved": True, "reason": "Carro esportivo Ferrari SF90 nitido"},
                ],
            }

        with patch("urllib.request.urlopen", side_effect=fake_urlopen), \
             patch.object(self.tools, "_verify_image_candidates_with_vision", side_effect=fake_vision):
            out = self.tools.search_and_project_image("Ferrari SF90")

        self.assertEqual(len(self.projected), 1)
        self.assertEqual(self.projected[0]["image_url"], "https://cdn.example.com/real-ferrari.jpg")
        self.assertIn("inspeção visual", out.lower())

    def test_technical_validation_filters_html_and_tiny_icon_before_projection(self):
        bing_html = (
            'm="{&quot;murl&quot;:&quot;https://cdn.example.com/html-blocked.jpg&quot;,&quot;desc&quot;:&quot;Notebook Pro&quot;,&quot;purl&quot;:&quot;https://unsplash.com/a&quot;}" '
            'm="{&quot;murl&quot;:&quot;https://cdn.example.com/tiny-icon.png&quot;,&quot;desc&quot;:&quot;Notebook Pro icon&quot;,&quot;purl&quot;:&quot;https://unsplash.com/b&quot;}" '
            'm="{&quot;murl&quot;:&quot;https://cdn.example.com/good-photo.png&quot;,&quot;desc&quot;:&quot;Notebook Pro foto&quot;,&quot;purl&quot;:&quot;https://pexels.com/c&quot;}"'
        )
        tiny_png = _make_png_bytes(32, 32)
        valid_png = _make_png_bytes(640, 480)

        def fake_urlopen(req, timeout=5):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            if "bing.com/images" in url:
                return _FakeHTTPResp(bing_html.encode("utf-8"), "text/html")
            if "wikipedia.org" in url:
                return _FakeHTTPResp(b'{"query":{"pages":{}}}', "application/json")
            if "html-blocked" in url:
                return _FakeHTTPResp(b"<html>403 Forbidden</html>", "text/html")
            if "tiny-icon" in url:
                return _FakeHTTPResp(tiny_png, "image/png")
            if "good-photo" in url:
                return _FakeHTTPResp(valid_png, "image/png")
            return _FakeHTTPResp(b"{}", "application/json")

        seen_by_vision = []

        def fake_vision(query, batch):
            seen_by_vision.extend([b["image_url"] for b in batch])
            return {"best_index": 0, "evaluations": [{"index": 0, "approved": True, "reason": "ok"}]}

        with patch("urllib.request.urlopen", side_effect=fake_urlopen), \
             patch.object(self.tools, "_verify_image_candidates_with_vision", side_effect=fake_vision):
            self.tools.search_and_project_image("Notebook Pro")

        self.assertEqual(seen_by_vision, ["https://cdn.example.com/good-photo.png"])
        self.assertEqual(self.projected[0]["image_url"], "https://cdn.example.com/good-photo.png")

    def test_vision_offline_gracefully_falls_back_to_best_technical_candidate(self):
        bing_html = (
            'm="{&quot;murl&quot;:&quot;https://cdn.example.com/fallback-good.png&quot;,&quot;desc&quot;:&quot;Montanha nevada&quot;,&quot;purl&quot;:&quot;https://unsplash.com/m&quot;}"'
        )
        valid_png = _make_png_bytes(800, 600)

        def fake_urlopen(req, timeout=5):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            if "bing.com/images" in url:
                return _FakeHTTPResp(bing_html.encode("utf-8"), "text/html")
            if "wikipedia.org" in url:
                return _FakeHTTPResp(b'{"query":{"pages":{}}}', "application/json")
            if "fallback-good" in url:
                return _FakeHTTPResp(valid_png, "image/png")
            return _FakeHTTPResp(b"{}", "application/json")

        with patch("urllib.request.urlopen", side_effect=fake_urlopen), \
             patch.object(self.tools, "_verify_image_candidates_with_vision", side_effect=TimeoutError("vision offline")):
            out = self.tools.search_and_project_image("Montanha nevada")

        self.assertEqual(len(self.projected), 1)
        self.assertEqual(self.projected[0]["image_url"], "https://cdn.example.com/fallback-good.png")
        self.assertIn("PROJEÇÃO HOLOGRÁFICA DE IMAGEM", out)

    def test_vision_verifier_uses_fallback_chain_and_parses_json_response(self):
        self.config.add_api_key("AIzaSyFakeVisionChainKey1234567", label="Vision", make_active=True, status="available")
        valid_png = _make_png_bytes(400, 300)
        batch = [
            {"title": "Cand 0", "source": "Web", "vision_jpeg": valid_png},
            {"title": "Cand 1", "source": "NASA", "vision_jpeg": valid_png},
        ]
        called_models = []

        class _FakeResp:
            def __init__(self, text: str):
                self.text = text

        class _FakeModels:
            def generate_content(self, model, contents, config):
                called_models.append(model)
                if model == "gemini-3.6-flash":
                    raise TimeoutError("3.6 timeout")
                return _FakeResp('```json\n{"best_index": 1, "evaluations": [{"index": 0, "approved": false, "reason": "Errado"}, {"index": 1, "approved": true, "reason": "Correto"}]}\n```')

        class _FakeClient:
            def __init__(self, **kwargs):
                self.models = _FakeModels()

        with patch("google.genai.Client", _FakeClient):
            verdict = self.tools._verify_image_candidates_with_vision("Planeta Marte", batch)

        self.assertIsNotNone(verdict)
        self.assertEqual(verdict["best_index"], 1)
        self.assertEqual(called_models[:2], ["gemini-3.6-flash", "gemini-3.8-flash"])

    def test_search_and_project_image_embeds_validated_image_data_url_for_planet_photos(self):
        bing_html = (
            'm="{&quot;murl&quot;:&quot;https://cdn.example.com/earth-nasa.jpg&quot;,&quot;desc&quot;:&quot;Planeta Terra visto do espaco&quot;,&quot;purl&quot;:&quot;https://solarsystem.nasa.gov/earth&quot;}"'
        )
        valid_png = _make_png_bytes(800, 600)

        def fake_urlopen(req, timeout=5):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            if "bing.com/images" in url:
                return _FakeHTTPResp(bing_html.encode("utf-8"), "text/html")
            if "wikipedia.org" in url:
                return _FakeHTTPResp(b'{"query":{"pages":{}}}', "application/json")
            if "earth-nasa.jpg" in url:
                return _FakeHTTPResp(valid_png, "image/png")
            return _FakeHTTPResp(b"{}", "application/json")

        with patch("urllib.request.urlopen", side_effect=fake_urlopen), \
             patch.object(
                 self.tools,
                 "_verify_image_candidates_with_vision",
                 return_value={"best_index": 0, "evaluations": [{"index": 0, "approved": True, "reason": "Terra real"}]},
             ):
            out = self.tools.search_and_project_image("planeta Terra")

        self.assertEqual(len(self.projected), 1)
        data_url = self.projected[0].get("image_data_url", "")
        self.assertTrue(data_url.startswith("data:image/jpeg;base64,"), f"Esperava image_data_url inline no payload, veio: {list(self.projected[0].keys())}")
        self.assertIn("terra", self.tools.search_and_project_image.__doc__.lower())
        self.assertIn("PROJEÇÃO HOLOGRÁFICA DE IMAGEM", out)

    def test_generate_image_uses_active_key_from_config_even_without_env(self):
        self.config.add_api_key("AIzaSyGeneratedImgKey987654321", label="Img", make_active=True, status="available")
        png_bytes = _make_png_bytes(256, 256)

        class _FakeInlineData:
            data = png_bytes
            mime_type = "image/png"

        class _FakePart:
            inline_data = _FakeInlineData()

        class _FakeContent:
            parts = [_FakePart()]

        class _FakeCandidate:
            content = _FakeContent()

        class _FakeResp:
            candidates = [_FakeCandidate()]

        used_keys = []

        class _FakeModels:
            def generate_content(self, **kwargs):
                return _FakeResp()

        class _FakeClient:
            def __init__(self, **kwargs):
                used_keys.append(kwargs.get("api_key"))
                self.models = _FakeModels()

        with patch.dict(os.environ, {"ELO_GOOGLE_API_KEY": "", "GEMINI_API_KEY": "", "GOOGLE_API_KEY": ""}, clear=False), \
             patch("google.genai.Client", _FakeClient):
            out = self.tools.generate_image("um gato astronauta", open_after=False)

        self.assertIn("IMAGEM GERADA COM SUCESSO", out)
        self.assertEqual(used_keys, ["AIzaSyGeneratedImgKey987654321"])
        self.assertTrue(self.projected[-1]["image_url"].startswith("data:image/png;base64,"))

    def test_nasa_celebration_nhq_penalized_below_canonical_planet_route(self):
        nhq_score = self.tools._score_nasa_item(
            {
                "title": "Mars Celebration",
                "description": "NASA team celebration event in auditorium.",
                "keywords": ["Mars", "Celebration"],
                "center": "NHQ",
            },
            "Mars",
            "Mars",
            people_requested=False,
        )
        jpl_score = self.tools._score_nasa_item(
            {
                "title": "Mars Planet Globe Mosaic",
                "description": "Orbiter view of planet Mars surface.",
                "keywords": ["Mars", "Planet", "Globe"],
                "center": "JPL",
            },
            "Mars",
            "Mars",
            people_requested=False,
        )
        self.assertLess(nhq_score, 0)
        self.assertGreater(jpl_score, 150)


if __name__ == "__main__":
    unittest.main()
