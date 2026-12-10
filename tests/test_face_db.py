import io
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

APP = Path(os.environ.get('ELO_TEST_ROOT', str(Path(__file__).resolve().parents[1])))
sys.path.insert(0, str(APP))

import elo_face_db  # noqa: E402


def png_bytes() -> bytes:
    from PIL import Image
    buffer = io.BytesIO()
    Image.new('RGB', (32, 32), (120, 90, 60)).save(buffer, format='PNG')
    return buffer.getvalue()


def vec(first: float = 0.0, second: float = 0.0) -> np.ndarray:
    value = np.zeros(elo_face_db.DIM)
    value[0], value[1] = first, second
    return value


BOX = (4, 20, 20, 4)


class ScriptedFaceDB(elo_face_db.FaceDB):
    """FaceDB sem dlib: cada chamada de detecção consome uma lista pré-definida."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.script = []

    def _detect(self, rgb):
        return self.script.pop(0) if self.script else []


class FakeResponse:
    def __init__(self, payload=None, status=200):
        self._payload = payload
        self.status_code = status
        self.text = str(payload)

    def json(self):
        return self._payload


class FakeSupabase:
    def __init__(self):
        self.calls = []
        self.fail = False
        self.remote_rows = []

    def request(self, method, url, headers=None, timeout=None, params=None, json=None):
        if self.fail:
            raise ConnectionError('offline')
        table = url.rsplit('/', 1)[-1]
        self.calls.append((method, table, params, json))
        if method == 'POST' and table == 'pessoas':
            return FakeResponse([{'id': 'pessoa-1', 'nome': json['nome']}])
        if method == 'GET' and table == 'faces':
            return FakeResponse(self.remote_rows if (params or {}).get('offset', 0) == 0 else [])
        return FakeResponse([])


class FaceDbTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.dir = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)

    def make(self, **kwargs):
        kwargs.setdefault('url', '')
        kwargs.setdefault('service_key', '')
        return ScriptedFaceDB(data_dir=self.dir, **kwargs)

    def test_register_requires_consent_and_valid_name(self):
        db = self.make()
        with self.assertRaises(PermissionError):
            db.register('Ana', [png_bytes()])
        with self.assertRaises(PermissionError):
            db.register('Ana', [png_bytes()], consent='sim')
        with self.assertRaises(ValueError):
            db.register('   ', [png_bytes()], consent=True)
        self.assertEqual(db.status()['amostras'], 0)

    def test_tolerance_decides_known_or_unknown(self):
        db = self.make()
        db.script = [[(BOX, vec())]]
        self.assertEqual(db.register('Ana', [png_bytes()], consent=True)['aceitas'], 1)
        db.script = [[(BOX, vec(0.45))], [(BOX, vec(0.55))]]
        near = db.recognize(png_bytes())[0]
        far = db.recognize(png_bytes())[0]
        self.assertEqual(near['nome'], 'Ana')
        self.assertEqual(far['nome'], elo_face_db.UNKNOWN)
        self.assertEqual(far['distancia'], 0.55)

    def test_recognize_without_registered_faces_is_unknown(self):
        db = self.make()
        db.script = [[(BOX, vec())]]
        found = db.recognize(png_bytes())
        self.assertEqual(found[0]['nome'], elo_face_db.UNKNOWN)
        self.assertIsNone(found[0]['distancia'])

    def test_box_is_mapped_back_to_original_resolution(self):
        from PIL import Image
        buffer = io.BytesIO()
        Image.new('RGB', (1280, 960), (0, 0, 0)).save(buffer, format='PNG')
        db = self.make()
        db.script = [[((10, 100, 50, 20), vec())]]
        box = db.recognize(buffer.getvalue())[0]['box']
        self.assertEqual(box, (20, 200, 100, 40))

    def test_photos_without_exactly_one_face_are_ignored(self):
        db = self.make()
        db.script = [[], [(BOX, vec()), (BOX, vec(1))], [(BOX, vec(0.1))]]
        result = db.register('Ana', [png_bytes()] * 3, consent=True)
        self.assertEqual(result['aceitas'], 1)
        self.assertEqual([why for _, why in result['ignoradas']], ['nenhum rosto', '2 rostos'])
        self.assertEqual(result['nuvem'], 'nao_configurada')

    def test_unreadable_image_is_ignored_not_fatal(self):
        db = self.make()
        result = db.register('Ana', [b'isto nao e uma imagem'], consent=True)
        self.assertEqual(result['aceitas'], 0)
        self.assertEqual(result['ignoradas'][0][1], 'imagem ilegível')

    def test_cache_survives_restart_without_pickle_and_reuses_name_case(self):
        db = self.make()
        db.script = [[(BOX, vec(0.2))], [(BOX, vec(0.3))]]
        db.register('João', [png_bytes()], consent=True)
        self.assertEqual(db.register('joão', [png_bytes()], consent=True)['nome'], 'João')
        again = self.make()
        self.assertEqual(again.people(), {'João': 2})
        with np.load(again.cache_path, allow_pickle=False) as data:
            self.assertEqual(data['vecs'].shape, (2, elo_face_db.DIM))

    def test_corrupted_cache_starts_empty(self):
        (self.dir / 'faces_cache.npz').write_bytes(b'lixo')
        self.assertEqual(self.make().status()['amostras'], 0)

    def test_missing_dependency_has_actionable_message(self):
        db = elo_face_db.FaceDB(data_dir=self.dir, url='', service_key='')
        with patch.dict(sys.modules, {'face_recognition': None}):
            with self.assertRaises(elo_face_db.FaceDependencyError) as caught:
                db.register('Ana', [png_bytes()], consent=True)
        self.assertIn('RECONHECIMENTO-FACIAL', str(caught.exception))

    def test_pkg_resources_fallback_serves_resource_filename_and_restores_state(self):
        with patch.dict(sys.modules, {'pkg_resources': None}):
            with elo_face_db._pkg_resources_fallback():
                from pkg_resources import resource_filename
                path = resource_filename('elo_face_db', 'models/x.dat')
            self.assertTrue(path.endswith(os.path.join('models', 'x.dat')))
            self.assertIsNone(sys.modules['pkg_resources'])

    def test_cloud_push_on_register_and_offline_fallback_then_sync(self):
        cloud = FakeSupabase()
        db = self.make(url='https://x.supabase.co', service_key='k', session=cloud)
        db.script = [[(BOX, vec(0.1))]]
        self.assertEqual(db.register('Ana', [png_bytes()], consent=True)['nuvem'], 'sincronizado')
        self.assertEqual([(m, t) for m, t, *_ in cloud.calls], [('POST', 'pessoas'), ('POST', 'faces')])
        self.assertEqual(db.status()['pendentes_nuvem'], 0)

        cloud.fail = True
        db.script = [[(BOX, vec(0.2))]]
        self.assertEqual(db.register('Ana', [png_bytes()], consent=True)['nuvem'], 'somente_local')
        self.assertEqual(db.status()['pendentes_nuvem'], 1)
        self.assertEqual(db.status()['amostras'], 2)

        cloud.fail = False
        cloud.remote_rows = [
            {'embedding': str(vec(0.1).tolist()), 'pessoas': {'nome': 'Ana'}},
            {'embedding': vec(0.2).tolist(), 'pessoas': {'nome': 'Ana'}},
            {'embedding': vec(0.9).tolist(), 'pessoas': None},
            {'embedding': [1.0, 2.0], 'pessoas': {'nome': 'Curto'}},
        ]
        self.assertEqual(db.sync(), 2)
        self.assertEqual(db.status()['pendentes_nuvem'], 0)
        self.assertEqual(self.make().people(), {'Ana': 2})

    def test_sync_failure_keeps_pending_local_data(self):
        cloud = FakeSupabase()
        db = self.make(url='https://x.supabase.co', service_key='k', session=cloud)
        cloud.fail = True
        db.script = [[(BOX, vec(0.1))]]
        db.register('Ana', [png_bytes()], consent=True)
        with self.assertRaises(elo_face_db.FaceCloudError):
            db.sync()
        self.assertEqual(db.people(), {'Ana': 1})

    def test_remove_deletes_cloud_first_and_keeps_local_if_cloud_fails(self):
        cloud = FakeSupabase()
        db = self.make(url='https://x.supabase.co', service_key='k', session=cloud)
        db.script = [[(BOX, vec(0.1))]]
        db.register('Ana', [png_bytes()], consent=True)
        cloud.fail = True
        with self.assertRaises(elo_face_db.FaceCloudError):
            db.remove('ana')
        self.assertEqual(db.people(), {'Ana': 1})
        cloud.fail = False
        result = db.remove('ana')
        self.assertEqual((result['removidas'], result['nuvem']), (1, 'removido'))
        self.assertEqual(cloud.calls[-1][:3], ('DELETE', 'pessoas', {'nome': 'eq.Ana'}))
        self.assertEqual(db.people(), {})

    def test_unconfigured_cloud_raises_clear_error(self):
        with self.assertRaises(elo_face_db.FaceCloudError):
            self.make().sync()


class FaceToolTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        test_env = {'ELO_DATA_DIR': self.temp.name}
        if os.name == 'nt' and os.environ.get('SYSTEMROOT'):
            test_env['SYSTEMROOT'] = os.environ['SYSTEMROOT']
        self.env = patch.dict(os.environ, test_env, clear=True)
        self.env.start()
        self._saved = {name: sys.modules.pop(name, None)
                       for name in ('elo_tools', 'elo_config', 'commercial_paths')}
        import elo_tools
        self.tools = elo_tools
        # As permissões de grupo têm testes próprios; aqui só interessa a lógica das ferramentas.
        self.policy = patch('tool_policy.check_tool', return_value=None)
        self.policy.start()
        self.db = ScriptedFaceDB(data_dir=Path(self.temp.name) / 'faces', url='', service_key='')
        self.tools._face_db_instance = self.db

    def tearDown(self):
        self.tools._face_db_instance = None
        self.tools.set_camera_vision_active(False)
        for name, module in self._saved.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module
        self.policy.stop()
        self.env.stop()
        self.temp.cleanup()

    def test_register_face_refuses_without_consent(self):
        self.tools.set_camera_vision_active(True)
        self.tools.set_latest_camera_frame(png_bytes())
        self.assertIn('consentimento', self.tools.register_face('Ana'))
        self.assertEqual(self.db.status()['amostras'], 0)

    def test_register_and_identify_from_camera_frame(self):
        self.tools.set_camera_vision_active(True)
        self.tools.set_latest_camera_frame(png_bytes())
        self.db.script = [[(BOX, vec(0.1))]]
        self.assertIn('Cadastrei 1 amostra', self.tools.register_face('Ana', consent_given=True))
        self.db.script = [[(BOX, vec(0.15))]]
        self.assertIn('Ana', self.tools.identify_face_on_camera())
        self.db.script = [[(BOX, vec(5.0))]]
        self.assertIn('não reconheço', self.tools.identify_face_on_camera())
        self.assertIn('Ana (1)', self.tools.list_known_faces())
        self.assertIn('Apaguei', self.tools.forget_face('Ana'))
        self.assertIn('Não há nenhum', self.tools.list_known_faces())

    def test_identify_needs_live_and_fresh_camera_frame(self):
        self.assertIn('não está transmitindo', self.tools.identify_face_on_camera())
        self.tools.set_camera_vision_active(True)
        self.tools.set_latest_camera_frame(png_bytes())
        self.tools._latest_camera_frame = (png_bytes(), time.monotonic() - 60)
        self.assertIn('não está transmitindo', self.tools.identify_face_on_camera())

    def test_turning_camera_off_discards_last_frame(self):
        self.tools.set_camera_vision_active(True)
        self.tools.set_latest_camera_frame(png_bytes())
        self.tools.set_camera_vision_active(False)
        self.assertIsNone(self.tools._latest_camera_frame)

    def test_tools_are_registered_and_mapped_in_policy(self):
        import tool_policy
        names = {'register_face', 'identify_face_on_camera', 'list_known_faces',
                 'forget_face', 'sync_face_database'}
        self.assertLessEqual(names, set(self.tools.TOOL_REGISTRY))
        mapped = tool_policy.GROUPS['computer'] | tool_policy.GROUPS['internet'] | tool_policy.SAFE_LOCAL
        self.assertLessEqual(names, mapped)
        self.assertNotIn('forget_face', tool_policy.AUTONOMOUS_READ_ONLY)


if __name__ == '__main__':
    unittest.main()
