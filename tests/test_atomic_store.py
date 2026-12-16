from pathlib import Path
from tempfile import TemporaryDirectory
import os
import unittest
from unittest.mock import patch

from secret_store import _replace_encrypted


class AtomicStoreTests(unittest.TestCase):
    def test_temporary_lock_is_retried(self):
        replace = os.replace
        calls = []

        def locked_once(src, dest):
            calls.append(src)
            if len(calls) == 1:
                raise PermissionError()
            replace(src, dest)

        with TemporaryDirectory() as folder:
            path = Path(folder) / "test.bin"
            with patch("secret_store.os.replace", locked_once):
                _replace_encrypted(path, b"sample")
            self.assertEqual(path.read_bytes(), b"sample")
            self.assertEqual(len(calls), 2)
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_persistent_lock_preserves_previous_data(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "test.bin"
            path.write_bytes(b"old")
            with patch("secret_store.os.replace", side_effect=PermissionError):
                with self.assertRaises(PermissionError):
                    _replace_encrypted(path, b"sample")
            self.assertEqual(path.read_bytes(), b"old")
            self.assertEqual(list(path.parent.iterdir()), [path])
