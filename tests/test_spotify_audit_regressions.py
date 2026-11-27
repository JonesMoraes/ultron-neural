import asyncio
import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import elo_spotify_cli as cli
import elo_tools as tools


FIRST = {"uri": "spotify:track:first", "title": "Primeira", "artist": "Artista",
         "description": "Primeira — Artista", "is_playing": True}
SECOND = {**FIRST, "uri": "spotify:track:second", "title": "Segunda"}


class SpotifyAuditRegressions(unittest.TestCase):
    def test_one_transport_sends_next(self):
        with (
            patch.object(tools, "_is_spotify_active_context", return_value=True),
            patch.object(cli, "is_cli_available", return_value=True),
            patch.object(cli, "get_now_playing", side_effect=[FIRST, SECOND]),
            patch.object(cli, "next_track", return_value=(True, "")) as next_track,
            patch.object(tools, "_send_windows_media_key") as key,
        ):
            self.assertIn("Segunda", tools.control_media_playback(action="next", target="spotify"))
            next_track.assert_called_once()
            key.assert_not_called()

    def test_explicit_pause_is_idempotent(self):
        paused = {**FIRST, "is_playing": False}
        with (
            patch.object(tools, "_is_spotify_active_context", return_value=True),
            patch.object(cli, "is_cli_available", return_value=True),
            patch.object(cli, "get_now_playing", return_value=paused),
            patch.object(cli, "pause") as pause,
            patch.object(tools, "_send_windows_media_key") as key,
        ):
            self.assertIn("já está pausado", tools.control_media_playback(action="pause", target="spotify"))
            pause.assert_not_called()
            key.assert_not_called()

    def test_timeout_after_dispatch_does_not_send_key(self):
        with (
            patch.object(tools, "_is_spotify_active_context", return_value=True),
            patch.object(cli, "is_cli_available", return_value=True),
            patch.object(cli, "get_now_playing", return_value=FIRST),
            patch.object(cli, "next_track", return_value=(False, "Timeout")),
            patch.object(tools, "_send_windows_media_key") as key,
        ):
            self.assertIn("confirm", tools.control_media_playback(action="next", target="spotify").lower())
            key.assert_not_called()

    def test_volume_is_queried_from_the_local_device(self):
        response = {"devices": [
            {"is_active": True, "is_self": False, "is_local": False, "volume": 21},
            {"is_self": True, "is_local": True, "volume": 64},
        ]}
        with patch.object(cli, "run_cli_command", return_value=(0, "", response)):
            self.assertEqual(cli.get_current_volume(local_only=True), 64)
        response["devices"].pop()
        with patch.object(cli, "run_cli_command", return_value=(0, "", response)):
            self.assertIsNone(cli.get_current_volume(local_only=True))

    def test_volume_reports_measured_level_and_rejects_failure(self):
        with (
            patch.object(cli, "is_cli_available", return_value=True),
            patch.object(cli, "set_volume", return_value=(True, "")),
            patch.object(cli, "get_current_volume", return_value=64),
        ):
            self.assertIn("64%", tools.set_music_volume(65, target="spotify"))
        with (
            patch.object(cli, "is_cli_available", return_value=True),
            patch.object(cli, "set_volume", return_value=(False, "falha simulada")),
        ):
            self.assertNotIn("ajustado para", tools.set_music_volume(22, target="spotify"))

    def test_liked_status_from_actual_cli_shape(self):
        for payload, expected in (({"contains": {FIRST["uri"]: True}}, True),
                                  ({"contains": {FIRST["uri"]: False}}, False),
                                  ({"contains": {}}, None)):
            with patch.object(cli, "run_cli_command", return_value=(0, "", payload)):
                self.assertIs(cli.is_track_liked(FIRST["uri"]), expected)

    def test_registered_tools_include_spotify_actions(self):
        for name in ("get_music_volume", "favorite_current_music", "register_spotify_playlist",
                     "create_spotify_playlist"):
            self.assertIn(name, tools.TOOL_REGISTRY)

    def test_identifies_paused_track(self):
        with (
            patch("elo_music.is_playing", return_value=False),
            patch.object(tools, "_detect_external_playing_music", return_value={
                "source": "Spotify Desktop", "status": "paused", "title": "Primeira", "artist": "Artista",
            }),
        ):
            reply = tools.get_current_song_info()
        self.assertIn("Primeira", reply)
        self.assertIn("pausada", reply)

    def test_playlist_creation_reads_uri_from_actual_text_response(self):
        uri = "spotify:playlist:2IrYqw4ZM8RF36nOgKoPv9"
        with patch.object(cli, "run_cli_command", return_value=(0, f"Created: Elo — QA  {uri}", None)) as run:
            self.assertEqual(cli.create_playlist("Elo — QA")[2], uri)
            run.assert_called_once_with(["playlist", "create", "Elo — QA"])

    def test_playlist_start_confirmation_matches_context(self):
        uri = "spotify:playlist:2IrYqw4ZM8RF36nOgKoPv9"
        with (
            patch.object(tools, "_load_user_spotify_playlists", return_value={}),
            patch.object(tools, "_get_spotify_desktop_hwnd", return_value=1),
            patch.object(tools, "_cleanup_zombie_spotify_processes"),
            patch.object(cli, "is_cli_available", return_value=True),
            patch.object(cli, "list_user_playlists", return_value=[]),
            patch.object(cli, "play_uri", return_value=(True, "")),
            patch.object(cli, "run_cli_command", return_value=(0, "", {"name": "Elo — QA"})),
            patch.object(cli, "get_now_playing", return_value={**FIRST, "context": "Outra playlist"}),
            patch("time.sleep"),
        ):
            self.assertIn("confirmar", tools.play_spotify(uri).lower())

    def test_duplicate_playlist_names_require_a_choice(self):
        with (
            patch.object(tools, "_is_spotify_desktop_running", return_value=True),
            patch.object(tools, "_load_user_spotify_playlists", return_value={"festa": "spotify:playlist:first"}),
            patch.object(cli, "is_cli_available", return_value=True),
            patch.object(cli, "list_user_playlists", return_value=[
                {"name": "Festa", "uri": "spotify:playlist:first"},
                {"name": "Festa", "uri": "spotify:playlist:second"},
            ]),
            patch.object(cli, "play_uri") as play,
        ):
            self.assertIn("mais de uma", tools.play_spotify("playlist Festa"))
            play.assert_not_called()

    def test_unlike_dispatches_the_correct_library_action(self):
        with (
            patch.object(cli, "is_cli_available", return_value=True),
            patch.object(cli, "unlike_track", return_value=(True, "")) as unlike,
            patch.object(cli, "like_track") as like,
        ):
            self.assertIn("removida", tools.control_media_playback(action="unlike"))
            unlike.assert_called_once()
            like.assert_not_called()

    def test_registered_creation_checks_private_playlist_identity(self):
        uri = "spotify:playlist:2IrYqw4ZM8RF36nOgKoPv9"
        with (
            patch.object(cli, "is_cli_available", return_value=True),
            patch.object(cli, "create_playlist", return_value=(True, "", uri)) as create,
            patch.object(cli, "get_playlist", return_value={
                "uri": uri, "name": "Elo — QA", "is_owned": True, "is_public": False,
            }),
        ):
            self.assertIn(uri, tools.execute_tool_by_name("create_spotify_playlist", {"name": "Elo — QA"}))
            create.assert_called_once_with("Elo — QA")

    def test_top_50_usa_does_not_fuzzy_match_top_50_cuba(self):
        saved = {
            "top 50 cuba": "spotify:playlist:6rQIMciLAwQQgSKcsYY2XX",
            "top 50 italia": "spotify:playlist:37i9dQZEVXbIQnj7RRhdSX",
            "top 50 colombia": "spotify:playlist:37i9dQZEVXbOa2lmxNORXQ",
            "top 50 estados unidos": "spotify:playlist:37i9dQZEVXbLRQDuF5jeBp",
            "top 50 mundo": "spotify:playlist:37i9dQZEVXbMDoHDwVN2tF",
            "top brasil": "spotify:playlist:37i9dQZF1DX0FOF1IUWK1W",
        }
        with (
            patch.object(tools, "_is_spotify_desktop_running", return_value=True),
            patch.object(tools, "_load_user_spotify_playlists", return_value=saved),
            patch.object(cli, "is_cli_available", return_value=True),
            patch.object(cli, "list_user_playlists", return_value=[]),
            patch.object(cli, "get_playlist", return_value={"name": "Top 50 – Estados Unidos", "track_count": 50}),
            patch.object(cli, "play_uri", return_value=(True, "OK")) as play,
            patch.object(cli, "get_now_playing", return_value={
                **FIRST, "context": "Top 50 – Estados Unidos",
            }),
        ):
            reply = tools.play_spotify("Top 50 USA")
        play.assert_called_once_with("spotify:playlist:37i9dQZEVXbLRQDuF5jeBp")
        self.assertIn("Estados Unidos", reply)

    def test_top_50_unlisted_country_searches_catalog_instead_of_fuzzy_collision(self):
        saved = {
            "top 50 cuba": "spotify:playlist:6rQIMciLAwQQgSKcsYY2XX",
            "top 50 italia": "spotify:playlist:37i9dQZEVXbIQnj7RRhdSX",
            "top 50 mundo": "spotify:playlist:37i9dQZEVXbMDoHDwVN2tF",
            "top brasil": "spotify:playlist:37i9dQZF1DX0FOF1IUWK1W",
        }
        japan_uri = "spotify:playlist:37i9dQZEVXbKXQ4mDTEBXq"
        catalog = [
            {"name": "Top 50 – Japão", "title": "Top 50 – Japão", "author": "Spotify", "artist": "Spotify", "uri": japan_uri},
            {"name": "Top 50 – Estados Unidos", "title": "Top 50 – Estados Unidos", "author": "Spotify", "artist": "Spotify", "uri": "spotify:playlist:usa"},
        ]
        with (
            patch.object(tools, "_is_spotify_desktop_running", return_value=True),
            patch.object(tools, "_load_user_spotify_playlists", return_value=saved),
            patch.object(cli, "is_cli_available", return_value=True),
            patch.object(cli, "list_user_playlists", return_value=[]),
            patch.object(cli, "search_catalog", return_value=catalog) as search,
            patch.object(cli, "get_playlist", return_value={"name": "Top 50 – Japão", "track_count": 50}),
            patch.object(cli, "play_uri", return_value=(True, "OK")) as play,
            patch.object(cli, "get_now_playing", return_value={**FIRST, "context": "Top 50 – Japão"}),
        ):
            reply = tools.play_spotify("Top 50 Japão")
        self.assertTrue(search.called)
        self.assertEqual(search.call_args_list[0].kwargs.get("type_"), "playlist")
        play.assert_called_once_with(japan_uri)
        self.assertIn("Japão", reply)

    def test_top_50_brasil_prefers_top_50_brasil_over_top_brasil(self):
        saved = {
            "top brasil": "spotify:playlist:37i9dQZF1DX0FOF1IUWK1W",
            "top 50 cuba": "spotify:playlist:6rQIMciLAwQQgSKcsYY2XX",
        }
        top50_br_uri = "spotify:playlist:37i9dQZEVXbMXbN3EUUhlg"

        def fake_search(q, type_="", limit=5):
            if "brazil" in q.lower():
                return [
                    {"name": "Top 50 – Brasil", "title": "Top 50 – Brasil", "author": "Spotify", "artist": "Spotify", "uri": top50_br_uri},
                    {"name": "Top Brasil", "title": "Top Brasil", "author": "Spotify", "artist": "Spotify", "uri": "spotify:playlist:37i9dQZF1DX0FOF1IUWK1W"},
                ]
            return [
                {"name": "Top Brasil", "title": "Top Brasil", "author": "Spotify", "artist": "Spotify", "uri": "spotify:playlist:37i9dQZF1DX0FOF1IUWK1W"},
                {"name": "Top 50 – Mundo", "title": "Top 50 – Mundo", "author": "Spotify", "artist": "Spotify", "uri": "spotify:playlist:37i9dQZEVXbMDoHDwVN2tF"},
            ]

        with (
            patch.object(tools, "_is_spotify_desktop_running", return_value=True),
            patch.object(tools, "_load_user_spotify_playlists", return_value=saved),
            patch.object(cli, "is_cli_available", return_value=True),
            patch.object(cli, "list_user_playlists", return_value=[]),
            patch.object(cli, "search_catalog", side_effect=fake_search),
            patch.object(cli, "get_playlist", return_value={"name": "Top 50 – Brasil", "track_count": 50}),
            patch.object(cli, "play_uri", return_value=(True, "OK")) as play,
            patch.object(cli, "get_now_playing", return_value={**FIRST, "context": "Top 50 – Brasil"}),
        ):
            reply = tools.play_spotify("Top 50 Brasil")
        play.assert_called_once_with(top50_br_uri)
        self.assertIn("Top 50 – Brasil", reply)

    def test_search_catalog_empty_type_respects_categories_order(self):
        empty_tracks_payload = {
            "tracks": [],
            "playlists": [{"name": "Top 50 – Estados Unidos", "author": "Spotify", "uri": "spotify:playlist:usa"}],
            "categories_order": ["playlists"],
        }
        with patch.object(cli, "run_cli_command", return_value=(0, "", empty_tracks_payload)):
            items = cli.search_catalog("Top 50 USA", type_="", limit=5)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["uri"], "spotify:playlist:usa")

        mixed_payload = {
            "tracks": [{"name": "AH HA", "uri": "spotify:track:ahha"}],
            "playlists": [{"name": "Top 50 – Estados Unidos", "author": "Spotify", "uri": "spotify:playlist:usa"}],
            "categories_order": ["playlists", "tracks"],
        }
        with patch.object(cli, "run_cli_command", return_value=(0, "", mixed_payload)):
            items = cli.search_catalog("Top 50 Estados Unidos", type_="", limit=5)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["uri"], "spotify:playlist:usa")

    def test_play_spotify_recognizes_tray_running_spotify_without_relaunching(self):
        track_uri = "spotify:track:57bgtoPSgt236HzfBOd8kj"
        with (
            patch.object(tools, "_is_spotify_desktop_running", return_value=False),
            patch.object(tools, "_load_user_spotify_playlists", return_value={}),
            patch.object(tools, "_cleanup_zombie_spotify_processes") as cleanup,
            patch.object(tools, "open_application") as open_app,
            patch.object(cli, "is_cli_available", return_value=True),
            patch.object(cli, "get_status", return_value={"running": True, "logged_in": True}) as status,
            patch.object(cli, "search_catalog", return_value=[{"title": "Thunderstruck", "artist": "AC/DC", "uri": track_uri}]),
            patch.object(cli, "play_uri", return_value=(True, "OK")) as play,
            patch.object(cli, "get_now_playing", return_value={**FIRST, "uri": track_uri, "title": "Thunderstruck"}),
        ):
            reply = tools.play_spotify("Thunderstruck")
        status.assert_called_once()
        cleanup.assert_not_called()
        open_app.assert_not_called()
        play.assert_called_once_with(track_uri)
        self.assertIn("Thunderstruck", reply)

    def test_play_spotify_cold_start_uses_adequate_status_timeout(self):
        track_uri = "spotify:track:57bgtoPSgt236HzfBOd8kj"
        seen_timeouts = []

        def fake_status(*, timeout_s=3.5):
            seen_timeouts.append(timeout_s)
            return {"running": len(seen_timeouts) >= 2, "logged_in": len(seen_timeouts) >= 2}

        with (
            patch.object(tools, "_is_spotify_desktop_running", return_value=False),
            patch.object(tools, "_load_user_spotify_playlists", return_value={}),
            patch.object(tools, "_cleanup_zombie_spotify_processes") as cleanup,
            patch.object(tools, "open_application") as open_app,
            patch.object(cli, "is_cli_available", return_value=True),
            patch.object(cli, "get_status", side_effect=fake_status),
            patch.object(cli, "search_catalog", return_value=[{"title": "Thunderstruck", "artist": "AC/DC", "uri": track_uri}]),
            patch.object(cli, "play_uri", return_value=(True, "OK")),
            patch.object(cli, "get_now_playing", return_value={**FIRST, "uri": track_uri, "title": "Thunderstruck"}),
            patch("time.sleep"),
        ):
            reply = tools.play_spotify("Thunderstruck")
        cleanup.assert_called_once()
        open_app.assert_called_once_with("Spotify")
        self.assertTrue(all(t >= 1.2 for t in seen_timeouts), f"Timeouts curtos demais: {seen_timeouts}")
        self.assertIn("Thunderstruck", reply)

    def test_playlist_confirmation_accepts_canonical_localized_context_and_rejects_wrong_country(self):
        usa_uri = "spotify:playlist:37i9dQZEVXbLRQDuF5jeBp"
        with (
            patch.object(tools, "_is_spotify_desktop_running", return_value=True),
            patch.object(tools, "_load_user_spotify_playlists", return_value={}),
            patch.object(cli, "is_cli_available", return_value=True),
            patch.object(cli, "get_playlist", return_value={"name": "Top 50 - USA", "track_count": 50}),
            patch.object(cli, "play_uri", return_value=(True, "OK")),
            patch.object(cli, "get_now_playing", return_value={**FIRST, "context": "Top 50 – Estados Unidos"}),
        ):
            reply_ok = tools.play_spotify(usa_uri)
        self.assertIn("tocando a playlist", reply_ok.lower())

        with (
            patch.object(tools, "_is_spotify_desktop_running", return_value=True),
            patch.object(tools, "_load_user_spotify_playlists", return_value={}),
            patch.object(cli, "is_cli_available", return_value=True),
            patch.object(cli, "get_playlist", return_value={"name": "Top 50 – Estados Unidos", "track_count": 50}),
            patch.object(cli, "play_uri", return_value=(True, "OK")),
            patch.object(cli, "get_now_playing", return_value={**FIRST, "context": "Top 50 - Cuba"}),
            patch("time.sleep"),
        ):
            reply_bad = tools.play_spotify(usa_uri)
        self.assertIn("confirmar", reply_bad.lower())

    def test_wait_for_playback_allows_slower_playlist_switch_beyond_1_8s(self):
        clock = iter([0.0, 0.0, 1.0, 2.2, 2.5])
        states = [
            {**FIRST, "context": "Antiga"},
            {**FIRST, "context": "Antiga"},
            {**FIRST, "context": "Top 50 – Estados Unidos"},
        ]
        with (
            patch.object(cli.time, "monotonic", side_effect=lambda: next(clock)),
            patch.object(cli.time, "sleep"),
            patch.object(cli, "get_now_playing", side_effect=states),
        ):
            confirmed = cli.wait_for_playback(lambda s: s.get("context") == "Top 50 – Estados Unidos")
        self.assertIsNotNone(confirmed)
        self.assertEqual(confirmed["context"], "Top 50 – Estados Unidos")

    def test_catalog_ranking_picks_matching_playlist_over_generic_first_result(self):
        viral_uri = "spotify:playlist:322Pqx9gqx9GZNEFexfVbl"
        catalog = [
            {"name": "Viral Hits", "title": "Viral Hits", "author": "Spotify", "artist": "Spotify", "uri": "spotify:playlist:37i9dQZF1DX2L0iB23Enbq"},
            {"name": "Viral 50 USA", "title": "Viral 50 USA", "author": "oni", "artist": "oni", "uri": viral_uri},
        ]
        with (
            patch.object(tools, "_is_spotify_desktop_running", return_value=True),
            patch.object(tools, "_load_user_spotify_playlists", return_value={}),
            patch.object(cli, "is_cli_available", return_value=True),
            patch.object(cli, "list_user_playlists", return_value=[]),
            patch.object(cli, "search_catalog", return_value=catalog),
            patch.object(cli, "get_playlist", return_value={"name": "Viral 50 USA", "track_count": 50}),
            patch.object(cli, "play_uri", return_value=(True, "OK")) as play,
            patch.object(cli, "get_now_playing", return_value={**FIRST, "context": "Viral 50 USA"}),
        ):
            reply = tools.play_spotify("Viral 50 USA")
        play.assert_called_once_with(viral_uri)
        self.assertIn("Viral 50 USA", reply)

    def test_spotify_cli_action_is_registered_and_authorized(self):
        import tool_policy
        self.assertIn("spotify_cli_action", tools.TOOL_REGISTRY)
        self.assertIn("spotify_cli_action", tool_policy.GROUPS["media"])

    def test_spotify_cli_action_search_and_list_playlists(self):
        with (
            patch.object(cli, "is_cli_available", return_value=True),
            patch.object(cli, "search_catalog", return_value=[
                {"title": "Top 50 – Japão", "artist": "Spotify", "uri": "spotify:playlist:jp", "type": "playlist"},
            ]) as search,
        ):
            raw = tools.spotify_cli_action(action="search", query="Top 50 Japão", item_type="playlist", limit=5)
        data = json.loads(raw)
        self.assertTrue(data["ok"])
        self.assertEqual(data["items"][0]["uri"], "spotify:playlist:jp")
        search.assert_called_once_with("Top 50 Japão", type_="playlist", limit=5)

        with (
            patch.object(cli, "is_cli_available", return_value=True),
            patch.object(cli, "list_user_playlists", return_value=[
                {"name": "Top 50 – Estados Unidos", "uri": "spotify:playlist:usa"},
                {"name": "Louvores Pentecostais", "uri": "spotify:playlist:louvor"},
            ]),
        ):
            raw_list = tools.spotify_cli_action(action="list_playlists", query="estados unidos")
        data_list = json.loads(raw_list)
        self.assertTrue(data_list["ok"])
        self.assertEqual(len(data_list["items"]), 1)
        self.assertEqual(data_list["items"][0]["uri"], "spotify:playlist:usa")

    def test_spotify_cli_action_playlist_inspect_queue_shuffle_repeat_history(self):
        with (
            patch.object(cli, "is_cli_available", return_value=True),
            patch.object(cli, "get_playlist", return_value={
                "uri": "spotify:playlist:p1", "name": "Minha Lista", "track_count": 2,
                "tracks": [{"name": "Faixa 1", "uri": "spotify:track:t1"}],
            }) as get_pl,
            patch.object(cli, "add_tracks_to_playlist", return_value=(True, "Added")) as add_pl,
            patch.object(cli, "add_to_queue", return_value=(True, "Queued")) as q_add,
            patch.object(cli, "get_queue", return_value={"currently_playing": {"name": "Faixa 1"}, "queue": []}),
            patch.object(cli, "set_shuffle", return_value=(True, "OK")) as shuf,
            patch.object(cli, "set_repeat", return_value=(True, "OK")) as rep,
            patch.object(cli, "get_history", return_value={"items": [{"name": "Recente 1"}]}) as hist,
        ):
            pl = json.loads(tools.spotify_cli_action(action="get_playlist", uri="spotify:playlist:p1", limit=10))
            self.assertTrue(pl["ok"])
            self.assertEqual(pl["playlist"]["name"], "Minha Lista")
            get_pl.assert_called_once_with("spotify:playlist:p1", include_tracks=True, limit=10)

            added = json.loads(tools.spotify_cli_action(action="playlist_add", uri="spotify:playlist:p1", value="spotify:track:t1,spotify:track:t2"))
            self.assertTrue(added["ok"])
            add_pl.assert_called_once_with("spotify:playlist:p1", ["spotify:track:t1", "spotify:track:t2"])

            queued = json.loads(tools.spotify_cli_action(action="queue_add", uri="spotify:track:t1"))
            self.assertTrue(queued["ok"])
            q_add.assert_called_once_with("spotify:track:t1")

            q_list = json.loads(tools.spotify_cli_action(action="queue_list"))
            self.assertTrue(q_list["ok"])
            self.assertIn("queue", q_list)

            sh = json.loads(tools.spotify_cli_action(action="shuffle", value="on"))
            self.assertTrue(sh["ok"])
            shuf.assert_called_once_with(True)

            rp = json.loads(tools.spotify_cli_action(action="repeat", value="track"))
            self.assertTrue(rp["ok"])
            rep.assert_called_once_with("track")

            hs = json.loads(tools.spotify_cli_action(action="history", value="recent", limit=5))
            self.assertTrue(hs["ok"])
            hist.assert_called_once_with(kind="recent", item_type="", limit=5)

    def test_spotify_cli_action_rejects_unknown_action(self):
        with patch.object(cli, "is_cli_available", return_value=True):
            res = json.loads(tools.spotify_cli_action(action="acao_invalida"))
        self.assertFalse(res["ok"])
        self.assertIn("supported_actions", res)


class SpotifyHudStartupTests(unittest.IsolatedAsyncioTestCase):
    async def test_new_connection_receives_paused_track_with_metadata(self):
        import ws_server

        socket = AsyncMock()
        socket.request = SimpleNamespace(path="/")
        received = asyncio.Event()

        async def send(raw):
            if json.loads(raw).get("type") == "music_hud":
                received.set()

        socket.send.side_effect = send
        socket.wait_closed = received.wait
        with (
            patch("elo_music.media_enabled", return_value=True),
            patch("elo_music.is_playing", return_value=False),
            patch.object(tools, "_detect_external_playing_music", return_value={
                **FIRST, "source": "Spotify Desktop", "status": "paused",
            }),
            patch.object(cli, "is_track_liked", return_value=True),
        ):
            await asyncio.wait_for(ws_server._handler(socket), timeout=2)
        messages = [json.loads(entry.args[0]) for entry in socket.send.await_args_list]
        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[1]["type"], "music_hud")
        self.assertEqual(messages[1]["track"]["title"], "Primeira")
        self.assertIs(messages[1]["track"]["is_playing"], False)
        self.assertIs(messages[1]["track"]["is_liked"], True)

    async def test_media_permission_disables_startup_snapshot(self):
        import ws_server

        socket = AsyncMock()
        socket.request = SimpleNamespace(path="/")
        inspected = asyncio.Event()
        loop = asyncio.get_running_loop()

        def media_disabled():
            loop.call_soon_threadsafe(inspected.set)
            return False

        socket.wait_closed = inspected.wait
        with (
            patch("elo_music.media_enabled", side_effect=media_disabled),
            patch.object(tools, "_detect_external_playing_music") as detect,
        ):
            await asyncio.wait_for(ws_server._handler(socket), timeout=2)
        self.assertEqual(socket.send.await_count, 1)
        detect.assert_not_called()
