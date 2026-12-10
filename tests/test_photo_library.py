from contextlib import closing
import sqlite3
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image
from PIL.TiffImagePlugin import IFDRational

from elo_face_db import FaceDependencyError
from elo_photo_library import PhotoLibrary


class PhotoLibraryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / 'fotos'
        self.root.mkdir()
        self.db = Path(self.temp.name) / 'library.sqlite3'

    def tearDown(self):
        self.temp.cleanup()

    def image(self, name, taken_at=None):
        path = self.root / name
        exif = Image.Exif()
        if taken_at:
            exif[34665] = {36867: taken_at}
            exif[34853] = {
                1: 'S', 2: tuple(IFDRational(value) for value in (23, 30, 0)),
                3: 'W', 4: tuple(IFDRational(value) for value in (46, 45, 0)),
            }
        Image.new('RGB', (32, 32), (80, 90, 100)).save(path, format='JPEG', exif=exif)
        return path

    def detector(self, rgb):
        return [((2, 20, 22, 4), np.array([0.1] + [0.0] * 127, dtype=float))]

    def test_index_is_incremental_and_keeps_original_path(self):
        first = self.image('maria.jpg')
        lib = PhotoLibrary(self.db, detector=self.detector)
        self.assertEqual(lib.index([self.root]), {'scanned': 1, 'added': 1, 'skipped': 0, 'faces': 1})
        self.assertEqual(lib.index(), {'scanned': 1, 'added': 0, 'skipped': 1, 'faces': 0})
        self.assertEqual(Path(lib.search()[0]['path']), first.resolve())

    def test_groups_label_and_hud_search(self):
        first = self.image('a.jpg', taken_at='2024:12:31 14:00:00')
        self.image('b.jpg', taken_at='2025:01:01 14:00:00')
        lib = PhotoLibrary(self.db, detector=self.detector)
        lib.index([self.root])
        groups = lib.group_unknown_faces(tolerance=0.52)
        self.assertEqual(groups[0]['faces'], 2)
        self.assertEqual(lib.label_group(groups[0]['id'], 'Maria', consent=True)['faces'], 2)
        result = lib.hud_search('fotos da Maria em 2024')
        self.assertEqual(result['total'], 1)
        self.assertEqual(result['items'][0]['path'], str(first.resolve()))
        self.assertEqual(result['items'][0]['latitude'], -23.5)
        self.assertEqual(result['items'][0]['longitude'], -46.75)
        self.assertEqual(len(lib.search(to_date='2024-12-31')), 1)
        self.assertEqual(lib.groups()[0]['label'], 'Maria')

        self.image('c.jpg', taken_at='2024:12:31 15:00:00')
        lib.index()
        self.assertEqual(lib.group_unknown_faces(), [{'id': groups[0]['id'], 'label': 'Maria', 'faces': 3}])
        self.assertEqual(lib.hud_search('Maria')['total'], 3)

    def test_detection_retries_without_requiring_photo_changes(self):
        self.image('a.jpg')
        self.image('b.jpg')

        def unavailable(rgb):
            raise FaceDependencyError('Dependência indisponível')

        lib = PhotoLibrary(self.db, detector=unavailable)
        self.assertEqual(lib.index([self.root])['added'], 2)
        self.assertEqual(lib.index(detect=False)['skipped'], 2)
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute('ALTER TABLE photos DROP COLUMN faces_indexed')

        detected = PhotoLibrary(self.db, detector=self.detector)
        self.assertEqual(detected.index()['faces'], 2)
        self.assertEqual(detected.index()['skipped'], 2)

    def test_roots_are_persisted(self):
        lib = PhotoLibrary(self.db)
        lib.add_root(self.root)
        self.assertEqual(PhotoLibrary(self.db).roots(), [str(self.root.resolve())])


if __name__ == '__main__':
    unittest.main()
