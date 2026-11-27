from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import installer_packaging


class InstallerPackagingTests(unittest.TestCase):
    def test_requires_compiler_and_keeps_output_inside_installation(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as folder:
            root = Path(folder)
            job = installer_packaging.InstallerJob(root)
            (root/'packaging').mkdir()
            (root/'packaging'/'ultron.iss').touch()
            with patch('installer_packaging.locate_compiler', return_value=None):
                self.assertFalse(job.start()['ok'])
            reached = threading.Event()
            finish = threading.Event()
            def compile_fake(command, *, cwd, **options):
                self.assertEqual(cwd,root)
                output = Path(command[1][2:])
                self.assertTrue(output.is_relative_to(root/'instaladores'))
                reached.set()
                finish.wait(5)
                (output/(command[2][2:]+'.exe')).write_bytes(b'MZfake')
                from types import SimpleNamespace
                return SimpleNamespace(returncode=0)
            with patch('installer_packaging.locate_compiler', return_value=root/'ISCC.exe'), patch('installer_packaging.subprocess.run',side_effect=compile_fake) as run:
                self.assertTrue(job.start()['ok'])
                self.assertTrue(reached.wait(5))
                self.assertEqual(job.start()['state'],'running')
                finish.set()
                job._worker.join(5)
                result = job.status()
                self.assertEqual(result['state'],'done')
                self.assertTrue(Path(result['path']).is_file())
                run.assert_called_once()
