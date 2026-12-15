"""Tests for close_visual_projection tool, ws_server wiring, and SOUL rules."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import elo_tools
import tool_policy


class CloseProjectionToolTests(unittest.TestCase):
    def setUp(self):
        elo_tools.clear_recent_execution_guards()

    def test_close_visual_projection_registered_and_emits_callback(self):
        self.assertIn("close_visual_projection", tool_policy.SAFE_LOCAL)
        self.assertIn("close_visual_projection", elo_tools.TOOL_REGISTRY)
        self.assertIn("close_visual_projection", {fn.__name__ for fn in elo_tools.get_all_tools()})
        self.assertEqual(elo_tools._TOOL_EFFECT_ACTION_MAP.get("close_visual_projection"), ("module_close", True))

        events: list[dict] = []
        elo_tools.set_close_visual_hud_callback(lambda payload: events.append(payload))
        try:
            out = elo_tools.close_visual_projection("news")
        finally:
            elo_tools.set_close_visual_hud_callback(None)

        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["target"], "news")
        self.assertIn("fechad", out.lower())

    def test_ws_server_and_souls_include_close_visual_projection(self):
        root = Path(__file__).resolve().parents[1]
        ws_src = (root / "ws_server.py").read_text(encoding="utf-8")
        elo_soul = (root / "ULTRON_SOUL.md").read_text(encoding="utf-8")
        jinx_soul = (root / "JINX_SOUL.md").read_text(encoding="utf-8")

        hud_src = (root / "ws_hud.py").read_text(encoding="utf-8")
        self.assertEqual(ws_src.count("set_close_visual_hud_callback"), 1)
        self.assertEqual(hud_src.count("set_close_visual_hud_callback"), 1)
        self.assertIn("close_visual_hud", hud_src)
        self.assertIn("close_visual_hud", ws_src)
        self.assertIn("close_visual_projection", elo_soul)
        self.assertIn("close_visual_projection", jinx_soul)


if __name__ == "__main__":
    unittest.main()
