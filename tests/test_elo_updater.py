import hashlib
import io
import os
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import elo_updater


class EloUpdaterTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        (self.root / ".git").mkdir()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_check_reports_updates_and_allows_only_clean_fast_forward(self):
        git_results = [
            elo_updater.OFFICIAL_REMOTE_HTTPS,
            "origin/main",
            "main",
            "",
            "origin/main",
            "0\t2",
            "",
            "abc1234",
        ]
        with patch.object(elo_updater, "_project_root", return_value=self.root), patch.object(
            elo_updater, "_git", side_effect=git_results
        ):
            result = elo_updater.check_for_updates()

        self.assertTrue(result["can_apply"])
        self.assertEqual(result["behind"], 2)
        self.assertEqual(result["latest_commit"], "abc1234")

    def test_check_blocks_updates_when_local_changes_exist(self):
        git_results = [
            elo_updater.OFFICIAL_REMOTE_HTTPS,
            "origin/main",
            "main",
            "",
            "origin/main",
            "0\t1",
            " M frontend/src/main.ts\n?? local-notes.txt",
            "abc1234",
        ]
        with patch.object(elo_updater, "_project_root", return_value=self.root), patch.object(
            elo_updater, "_git", side_effect=git_results
        ):
            result = elo_updater.check_for_updates()

        self.assertFalse(result["can_apply"])
        self.assertEqual(result["local_changes"], 2)
        self.assertIn("alterações locais", result["message"])

    def test_apply_does_not_merge_when_worktree_is_not_safe(self):
        blocked = {"ok": True, "can_apply": False, "updated": False, "local_changes": 1}
        with patch.object(elo_updater, "check_for_updates", return_value=blocked), patch.object(
            elo_updater, "_git"
        ) as git:
            result = elo_updater.apply_updates()

        self.assertIs(result, blocked)
        git.assert_not_called()

    def test_apply_fast_forwards_and_marks_restart_required(self):
        available = {
            "ok": True,
            "can_apply": True,
            "updated": False,
            "behind": 2,
        }
        with patch.object(elo_updater, "check_for_updates", return_value=available), patch.object(
            elo_updater, "_project_root", return_value=self.root
        ), patch.object(elo_updater, "_git", side_effect=["origin/main", "", "fedcba9"]) as git:
            result = elo_updater.apply_updates()

        self.assertTrue(result["updated"])
        self.assertTrue(result["restart_required"])
        self.assertEqual(result["latest_commit"], "fedcba9")
        self.assertEqual(git.call_args_list[1].args[1:4], ("merge", "--ff-only", "origin/main"))

    def test_frozen_app_checks_github_release_versions(self):
        release = {
            "version": "2.8.1.42",
            "version_parts": (2, 8, 1, 42),
            "release_url": "https://github.com/JonesMoraes/ultron-neural/releases/tag/v2.8.1.42",
        }
        with patch.object(elo_updater.sys, "frozen", True, create=True), patch.object(
            elo_updater, "_current_version", return_value="2.8.1.0"
        ), patch.object(elo_updater, "_release_update_info", return_value=release):
            result = elo_updater.check_for_updates()

        self.assertEqual(result["channel"], "release")
        self.assertEqual(result["current_version"], "2.8.1.0")
        self.assertEqual(result["latest_version"], "2.8.1.42")
        self.assertTrue(result["can_apply"])

    def test_release_manifest_requires_official_assets_and_matching_version(self):
        installer_name = "Instalar_ULTRON_Neural-2.8.1.42.exe"
        release = {
            "tag_name": "v2.8.1.42",
            "draft": False,
            "prerelease": False,
            "html_url": "https://github.com/JonesMoraes/ultron-neural/releases/tag/v2.8.1.42",
            "assets": [
                {
                    "name": "ultron-update.json",
                    "browser_download_url": "https://github.com/JonesMoraes/ultron-neural/releases/download/v2.8.1.42/ultron-update.json",
                },
                {
                    "name": installer_name,
                    "size": 4,
                    "browser_download_url": f"https://github.com/JonesMoraes/ultron-neural/releases/download/v2.8.1.42/{installer_name}",
                },
            ],
        }
        digest = hashlib.sha256(b"ULTR").hexdigest()
        manifest = json.dumps({"version": "2.8.1.42", "asset": installer_name, "sha256": digest}).encode()
        with patch.object(elo_updater, "_release_json", return_value=release), patch.object(
            elo_updater, "urlopen", return_value=io.BytesIO(manifest)
        ):
            result = elo_updater._release_update_info()

        self.assertEqual(result["version"], "2.8.1.42")
        self.assertEqual(result["sha256"], digest)
        self.assertEqual(result["size"], 4)

    def test_download_launches_only_after_checksum_matches(self):
        payload = b"ULTR"
        release = {
            "version": "2.8.1.42",
            "installer_url": "https://github.com/JonesMoraes/ultron-neural/releases/download/v2.8.1.42/installer.exe",
            "installer_name": "Instalar_ULTRON_Neural-2.8.1.42.exe",
            "sha256": hashlib.sha256(payload).hexdigest(),
            "size": len(payload),
        }
        platform_os = self.enterContext(patch.object(elo_updater, "os", wraps=os))
        platform_os.name = "nt"
        with tempfile.TemporaryDirectory() as temp_dir, patch.object(
            elo_updater.tempfile, "gettempdir", return_value=temp_dir
        ), patch.object(elo_updater, "urlopen", return_value=io.BytesIO(payload)), patch.object(
            elo_updater.subprocess, "Popen"
        ) as popen:
            result = elo_updater._download_and_launch_installer(release)

        self.assertTrue(result["updated"])
        self.assertTrue(result["restart_required"])
        args = popen.call_args.args[0]
        self.assertTrue(args[0].endswith(".exe"))
        self.assertEqual(args[1:], ["/SP-"])
        self.assertIn("preservadas", result["message"])

    def test_download_rejects_checksum_mismatch_without_launching(self):
        release = {
            "version": "2.8.1.42",
            "installer_url": "https://github.com/JonesMoraes/ultron-neural/releases/download/v2.8.1.42/installer.exe",
            "installer_name": "Instalar_ULTRON_Neural-2.8.1.42.exe",
            "sha256": "0" * 64,
            "size": 4,
        }
        platform_os = self.enterContext(patch.object(elo_updater, "os", wraps=os))
        platform_os.name = "nt"
        with tempfile.TemporaryDirectory() as temp_dir, patch.object(
            elo_updater.tempfile, "gettempdir", return_value=temp_dir
        ), patch.object(elo_updater, "urlopen", return_value=io.BytesIO(b"ULTR")), patch.object(
            elo_updater.subprocess, "Popen"
        ) as popen:
            with self.assertRaisesRegex(elo_updater.UpdateError, "integridade"):
                elo_updater._download_and_launch_installer(release)

        popen.assert_not_called()


if __name__ == "__main__":
    unittest.main()
