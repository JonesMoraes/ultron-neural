import importlib
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from link_fixture import directory_link

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

class MusicSecurityTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        env=patch.dict(os.environ,{'ELO_DATA_DIR':str(self.root/'data')});env.start();self.addCleanup(env.stop)
        saved = {
            name: sys.modules.pop(name, None)
            for name in ('elo_music', 'elo_config', 'commercial_paths')
        }
        def _restore():
            for name, mod in saved.items():
                if mod is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = mod
        self.addCleanup(_restore)
        self.music=importlib.import_module('elo_music')
        self.config=importlib.import_module('elo_config')
        self.allowed=self.root/'allowed';self.allowed.mkdir()
        self.private=self.root/'private';self.private.mkdir()
        self.song=self.allowed/'Artist - Track.mp3';self.song.write_bytes(b'allowed-audio')
        self.secret=self.private/'Other - Track.mp3';self.secret.write_bytes(b'private-audio')
    def enable(self):
        self.config.save_config({'permissions':{'media':True},'allowed_paths':[str(self.allowed)]})

    def test_media_opt_out_blocks_read_and_discovery(self):
        self.config.save_config({'permissions': {'media': False}})
        self.assertIsNone(self.music.resolve_track_file(str(self.song)))
        self.assertEqual(self.music.scan_folder_tracks(self.allowed),[])
        self.assertIsNone(self.music.resolve_folder_path(str(self.allowed)))
        self.assertEqual(self.music.list_tracks(),[])
        self.assertFalse(self.music.load_external_folder(str(self.allowed))['ok'])

    def test_enabled_media_resolves_only_allowed_audio_and_owned_library(self):
        self.enable()
        internal=self.music.ensure_music_dir()/'Local.mp3';internal.write_bytes(b'owned-audio')
        self.assertEqual(self.music.resolve_track_file(str(self.song)),self.song.resolve())
        self.assertEqual(self.music.resolve_track_file('Local.mp3'),internal.resolve())
        self.assertIsNone(self.music.resolve_track_file(str(self.secret)))
        self.assertIsNone(self.music.resolve_track_file('../Local.mp3'))
        non_audio=self.allowed/'credentials.txt';non_audio.write_text('fixture')
        self.assertIsNone(self.music.resolve_track_file(str(non_audio)))

    def test_catalog_and_scanner_ignore_unapproved_legacy_folders(self):
        self.enable()
        self.music._save_library_config({'external_folders':[str(self.allowed),str(self.private)]})
        self.assertEqual(self.music.scan_folder_tracks(self.private),[])
        paths=[track['path'] for track in self.music.list_tracks()]
        self.assertEqual(paths,[str(self.song.resolve())])
        self.assertFalse(self.music.load_external_folder(str(self.private),copy_to_library=True)['ok'])

    def test_folder_name_discovery_never_scans_outside_authorized_roots(self):
        self.enable()
        playlist=self.allowed/'Playlist';playlist.mkdir()
        real_iterdir=Path.iterdir
        def guarded_iterdir(path):
            resolved=path.resolve()
            if not (resolved.is_relative_to(self.allowed.resolve()) or resolved.is_relative_to(self.music.MUSIC_DIR.resolve())):
                raise AssertionError('Discovery escaped the authorized fixture roots')
            return real_iterdir(path)
        with patch.object(Path,'iterdir',guarded_iterdir):
            self.assertEqual(self.music.resolve_folder_path('Playlist'),playlist.resolve())
            self.assertIsNone(self.music.resolve_folder_path('not-present'))

    def test_revoking_media_or_allowed_root_invalidates_cached_current_track(self):
        self.enable();self.music.set_current_track({'path':str(self.song),'filename':self.song.name})
        self.config.save_config({'allowed_paths':[]})
        self.assertIsNone(self.music.resolve_track_file(str(self.song)))
        self.assertIsNone(self.music.get_current_track())
        self.config.save_config({'permissions':{'media':False}})
        self.assertEqual(self.music.list_tracks(),[])

    def test_links_to_private_audio_are_neither_streamed_nor_listed(self):
        self.enable();directory=self.allowed/'escape'
        try:directory_link(directory,self.private,self.root)
        except OSError:self.skipTest('Temporary symlink/junction unavailable')
        link=directory/self.secret.name
        self.assertIsNone(self.music.resolve_track_file(str(link)))
        self.assertEqual([t['filename'] for t in self.music.scan_folder_tracks(self.allowed)],[self.song.name])

    def test_owned_library_junction_is_not_scanned_or_used_as_copy_destination(self):
        self.enable()
        try:directory_link(self.music.MUSIC_DIR,self.private,self.root)
        except OSError:self.skipTest('Temporary symlink/junction unavailable')
        real_iterdir=Path.iterdir
        unauthorized_scans=[]
        def guard(path):
            if path.resolve().is_relative_to(self.private.resolve()):
                unauthorized_scans.append(path)
                raise AssertionError('Owned library link scanned an unauthorized folder')
            return real_iterdir(path)
        with patch.object(Path,'iterdir',guard):
            self.assertEqual(self.music.list_tracks(),[])
        self.assertEqual(unauthorized_scans,[])
        self.assertFalse(self.music.load_external_folder(str(self.allowed),copy_to_library=True)['ok'])
        self.assertFalse((self.private/self.song.name).exists())

    def test_buyer_track_metadata_does_not_inherit_personal_favorite_heuristics(self):
        self.enable()
        track=self.allowed/'ZZ - Highway to Hell.mp3';track.write_bytes(b'fixture-audio')
        loaded=self.music.load_external_folder(str(self.allowed))
        self.assertTrue(loaded['ok'])
        result=next(t for t in loaded['tracks'] if t['filename']==track.name)
        self.assertEqual(result['title'],'Highway to Hell')
        self.assertEqual(result['artist'],'ZZ')
        self.assertFalse(result['is_favorite'])
        self.assertEqual(self.music.get_favorite_track()['filename'],self.song.name)

    def test_bundled_favorite_track_seeds_into_owned_library_and_marks_exact_filename(self):
        self.enable()
        seeded=self.music.seed_favorite_track()
        self.assertIsNotNone(seeded)
        self.assertEqual(seeded.name,'AC DC - Highway to Hell.mp3')
        self.assertTrue(seeded.exists())
        fav=self.music.get_favorite_track()
        self.assertIsNotNone(fav)
        self.assertEqual(fav['filename'],'AC DC - Highway to Hell.mp3')
        self.assertEqual(fav['title'],'Highway to Hell')
        self.assertEqual(fav['artist'],'AC/DC')
        self.assertTrue(fav['is_favorite'])

    def test_find_matching_track_returns_none_for_unmatched_query_and_authorizes_chosen_folder(self):
        self.enable()
        self.music.seed_favorite_track()
        self.assertIsNone(self.music.find_matching_track('Musica Inexistente XYZ'))
        fav_match=self.music.find_matching_track('Highway to Hell')
        self.assertIsNotNone(fav_match)
        self.assertEqual(fav_match['filename'],'AC DC - Highway to Hell.mp3')
        new_folder=self.root/'minhas_musicas';new_folder.mkdir()
        custom_song=new_folder/'Cantor - Minha Cancao.mp3';custom_song.write_bytes(b'custom-audio')
        loaded=self.music.authorize_and_load_folder(str(new_folder))
        self.assertTrue(loaded['ok'])
        found=self.music.find_matching_track('Minha Cancao')
        self.assertIsNotNone(found)
        self.assertEqual(found['filename'],'Cantor - Minha Cancao.mp3')

    def test_bundled_consciencia_digital_seeds_with_moreira_labs_artist_and_matches_queries(self):
        self.enable()
        seeded_fav = self.music.seed_favorite_track()
        self.assertIsNotNone(seeded_fav)
        self.assertEqual(seeded_fav.name, 'AC DC - Highway to Hell.mp3')

        tracks = self.music.list_tracks(include_external=False)
        by_name = {t['filename']: t for t in tracks}
        self.assertIn('AC DC - Highway to Hell.mp3', by_name)
        self.assertIn('Consciência Digital.mp3', by_name)

        cd = by_name['Consciência Digital.mp3']
        self.assertEqual(cd['title'], 'Consciência Digital')
        self.assertEqual(cd['artist'], 'Moreira Labs')
        self.assertFalse(cd['is_favorite'])

        self.assertEqual(self.music.find_matching_track('Consciência Digital')['filename'], 'Consciência Digital.mp3')
        self.assertEqual(self.music.find_matching_track('consciencia')['filename'], 'Consciência Digital.mp3')
        self.assertEqual(self.music.find_matching_track('Moreira Labs')['filename'], 'Consciência Digital.mp3')
        self.assertEqual(self.music.find_matching_track('homem de ferro')['filename'], 'AC DC - Highway to Hell.mp3')

    def test_current_song_info_reports_actual_playing_track_after_skip_and_stop(self):
        self.enable()
        self.music.seed_favorite_track()
        elo_tools = importlib.import_module('elo_tools')
        self.addCleanup(elo_tools.set_music_hud_callback, None)
        self.addCleanup(elo_tools.set_song_title_hud_callback, None)

        ext_patch = patch.object(elo_tools, '_detect_external_playing_music', return_value=None)
        ext_patch.start()
        self.addCleanup(ext_patch.stop)

        title_events = []
        elo_tools.set_song_title_hud_callback(title_events.append)

        # Before anything plays, must NOT invent Highway to Hell
        idle_reply = elo_tools.get_current_song_info()
        self.assertNotIn('Highway to Hell', idle_reply)
        self.assertEqual(title_events, [])

        # Play favorite, then skip to next (Consciência Digital)
        elo_tools.play_music(favorite=True)
        elo_tools.control_music(action='next')
        skipped_reply = elo_tools.get_current_song_info()
        self.assertIn('Consciência Digital', skipped_reply)
        self.assertIn('Moreira Labs', skipped_reply)
        self.assertEqual(title_events[-1]['title'], 'Consciência Digital')
        self.assertEqual(title_events[-1]['artist'], 'Moreira Labs')

        # Stop playback: must clear active song and NOT fall back to Highway to Hell
        elo_tools.control_music(action='stop')
        self.assertFalse(self.music.is_playing())
        stopped_reply = elo_tools.get_current_song_info()
        self.assertNotIn('Highway to Hell', stopped_reply)
        self.assertNotIn('Consciência Digital', stopped_reply)

    def test_idle_tab_unload_cannot_clear_another_tabs_active_playback(self):
        self.enable()
        self.music.seed_bundled_tracks()
        tracks = self.music.list_tracks()
        cd = next(t for t in tracks if t['filename'] == 'Consciência Digital.mp3')

        ok, synced = self.music.set_playback_state(cd, True, client_id='tab-active')
        self.assertTrue(ok)
        self.assertEqual(synced['title'], 'Consciência Digital')
        self.assertTrue(self.music.is_playing())

        # A second idle/reloading tab unloading must NOT erase tab-active's playback
        self.music.set_playback_state(None, False, client_id='tab-reloading', from_unload=True)
        self.assertTrue(self.music.is_playing())
        self.assertEqual(self.music.get_active_track()['title'], 'Consciência Digital')

        # Unload from another non-explicit tab while tab-active owns playback is also ignored
        self.music.set_playback_state(None, False, client_id='tab-other')
        self.assertTrue(self.music.is_playing())
        self.assertEqual(self.music.get_active_track()['title'], 'Consciência Digital')

        # Explicit user close on any tab OR unload from the active owner clears playback
        self.music.set_playback_state(None, False, client_id='tab-active', from_unload=True)
        self.assertFalse(self.music.is_playing())
        self.assertIsNone(self.music.get_active_track())

if __name__=='__main__':unittest.main()
