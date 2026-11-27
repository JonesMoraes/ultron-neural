"""Regressões de esportes (ESPN + Google + filtro futuro) e trava anti-duplicação."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import elo_tools
import espn_scores

BRT = timezone(timedelta(hours=-3))


def _make_espn_event(event_id: str, home: str, away: str, iso_date: str, state: str, home_score: str = "0", away_score: str = "0") -> dict:
    return {
        "id": event_id,
        "name": f"{away} at {home}",
        "shortName": f"{away[:3].upper()} @ {home[:3].upper()}",
        "date": iso_date,
        "status": {
            "displayClock": "90'" if state == "post" else "0'",
            "period": 2 if state == "post" else 0,
            "type": {
                "state": state,
                "name": "STATUS_FINAL" if state == "post" else ("STATUS_IN_PROGRESS" if state == "in" else "STATUS_SCHEDULED"),
                "description": "Final" if state == "post" else ("In Progress" if state == "in" else "Scheduled"),
                "detail": "FT" if state == "post" else ("45'" if state == "in" else "Scheduled"),
            },
        },
        "competitions": [
            {
                "date": iso_date,
                "altGameNote": "Brasileirão Série A",
                "competitors": [
                    {
                        "homeAway": "home",
                        "score": home_score,
                        "team": {"id": "1", "displayName": home, "shortDisplayName": home, "abbreviation": home[:3].upper(), "logo": ""},
                    },
                    {
                        "homeAway": "away",
                        "score": away_score,
                        "team": {"id": "2", "displayName": away, "shortDisplayName": away, "abbreviation": away[:3].upper(), "logo": ""},
                    },
                ],
            }
        ],
        "links": [{"href": f"https://www.espn.com/soccer/match/_/gameId/{event_id}", "rel": ["summary"]}],
    }


class SportsAndDedupTests(unittest.TestCase):
    def setUp(self) -> None:
        elo_tools.clear_recent_execution_guards()

    def test_palmeiras_default_query_excludes_past_and_fetches_upcoming_from_now_onward(self):
        now = datetime(2026, 11, 15, 14, 0, tzinfo=BRT)
        past_today = _make_espn_event("100", "Palmeiras", "Corinthians", "2026-11-15T14:00:00Z", "post", "2", "0")
        yesterday = _make_espn_event("101", "Palmeiras", "Bahia", "2026-11-14T22:00:00Z", "post", "1", "1")
        future_game = _make_espn_event("102", "Cruzeiro", "Palmeiras", "2026-11-18T23:30:00Z", "pre")

        def fake_fetcher(sport, league, dates=None):
            if dates and "20261118" in dates:
                return {"events": [future_game], "leagues": [{"name": "Brasileirão"}]}
            if dates and "20261114" in dates:
                return {"events": [yesterday], "leagues": [{"name": "Brasileirão"}]}
            return {"events": [past_today], "leagues": [{"name": "Brasileirão"}]}

        res = espn_scores.query_scoreboard("jogos do Palmeiras", fetcher=fake_fetcher, now=now)
        ids = [m["id"] for m in res["matches"]]
        self.assertEqual(ids, ["102"])

    def test_explicit_past_or_delayed_score_query_allows_finished_matches(self):
        now = datetime(2026, 11, 15, 14, 0, tzinfo=BRT)
        yesterday_game = _make_espn_event("101", "Palmeiras", "Bahia", "2026-11-14T22:00:00Z", "post", "3", "1")

        def fake_fetcher(sport, league, dates=None):
            return {"events": [yesterday_game], "leagues": [{"name": "Brasileirão"}]}

        res = espn_scores.query_scoreboard("qual foi o placar do jogo atrasado de ontem do Palmeiras", fetcher=fake_fetcher, now=now)
        ids = [m["id"] for m in res["matches"]]
        self.assertEqual(ids, ["101"])

    def test_get_sports_scoreboard_uses_google_grounding_when_espn_misses_specific_match(self):
        captured_hud: list[dict] = []
        elo_tools.set_sports_hud_callback(lambda payload: captured_hud.append(payload))
        try:
            miss_payload = {
                "league": "Futebol — ESPN",
                "matches": [],
                "query": "quando é o próximo jogo do Palmeiras pela Libertadores",
                "outcome": "not_found",
                "message": "Não encontrei partida correspondente na cobertura consultada da ESPN.",
                "partial": False,
                "queried_at": "15/11/2026 14:00:00 BRT",
                "sources": [],
                "errors": [],
                "mode": "upcoming",
            }
            google_result = {
                "summary": "Palmeiras x Peñarol está marcado para 19/11/2026 às 21:30 BRT pela Libertadores.",
                "sources": [
                    {
                        "title": "ge.globo.com",
                        "link": "https://ge.globo.com/futebol/times/palmeiras/",
                        "snippet": "Palmeiras enfrenta Peñarol na quinta-feira.",
                        "domain": "ge.globo.com",
                    }
                ],
            }
            with patch("elo_tools._fetch_espn_sports_scoreboard", return_value=miss_payload), \
                 patch("tool_policy.check_tool", return_value=None), \
                 patch("elo_tools._google_search_grounding", return_value=google_result) as mock_google:
                out = elo_tools.get_sports_scoreboard("quando é o próximo jogo do Palmeiras pela Libertadores")
        finally:
            elo_tools.set_sports_hud_callback(None)

        self.assertTrue(mock_google.called)
        google_prompt_q = mock_google.call_args[0][0]
        self.assertIn("Palmeiras", google_prompt_q)
        self.assertIn("2026", google_prompt_q)
        self.assertIn("Peñarol", out)
        self.assertTrue(captured_hud)
        self.assertEqual(captured_hud[0].get("source_label"), "GOOGLE")
        self.assertIn("Peñarol", captured_hud[0].get("google_summary", ""))

    def test_create_document_and_follow_up_open_do_not_open_chrome_twice(self):
        with tempfile.TemporaryDirectory() as tmp:
            desk = Path(tmp) / "Desktop"
            desk.mkdir(parents=True, exist_ok=True)

            def fake_subprocess_run(cmd, *args, **kwargs):
                for part in cmd:
                    if isinstance(part, str) and part.startswith("--print-to-pdf="):
                        pdf_out = Path(part.split("=", 1)[1])
                        pdf_out.write_bytes(b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n")
                class _R:
                    returncode = 0
                    stdout = ""
                    stderr = ""
                return _R()

            launch_calls: list[str] = []
            with patch("elo_tools.DESKTOP_PATH", desk), \
                 patch("elo_tools.authorize_path", side_effect=lambda p: Path(p)), \
                 patch("tool_policy.check_tool", return_value=None), \
                 patch("elo_tools.find_chrome_executable", return_value=r"C:\Chrome\chrome.exe"), \
                 patch("elo_tools.find_edge_executable", return_value=""), \
                 patch("elo_tools.os.path.isfile", return_value=True), \
                 patch("elo_tools.subprocess.run", side_effect=fake_subprocess_run), \
                 patch("elo_tools.launch_on_user_desktop", side_effect=lambda cmd, cwd=None: (launch_calls.append(cmd) or (True, "ok"))):
                res1 = elo_tools.create_document("Relatorio Teste", "# Item 1", format="pdf", file_name="rel_teste", open_after=True)
                res2 = elo_tools.create_document("Relatorio Teste", "# Item 1", format="pdf", file_name="rel_teste", open_after=True)
                res3 = elo_tools.open_system_target("pdf")
                pdf_file = (desk / "Documentos_Elo" / "rel_teste.pdf").resolve().as_uri()
                res4 = elo_tools.open_browser_url(pdf_file)

            self.assertIn("DOCUMENTO CRIADO COM SUCESSO", res1)
            self.assertIn("rel_teste.pdf", res2)
            self.assertIn("rel_teste.pdf", res3)
            self.assertIn("rel_teste.pdf", res4)
            self.assertEqual(len(launch_calls), 1, f"Chrome launched more than once: {launch_calls}")

    def setUp(self):
        elo_tools.clear_recent_execution_guards()

    def test_identical_side_effect_tool_calls_in_short_window_are_deduplicated(self):
        runs: list[str] = []
        with patch("tool_policy.check_tool", return_value=None), \
             patch("elo_tools._run_powershell_impl", side_effect=lambda cmd, timeout=60: (runs.append(cmd) or "ok-cmd")):
            first = elo_tools.run_command("echo elo")
            second = elo_tools.run_command("echo elo")

        self.assertEqual(len(runs), 1)
        self.assertIn("ok-cmd", first)
        self.assertIn("ok-cmd", second)


if __name__ == "__main__":
    unittest.main()
