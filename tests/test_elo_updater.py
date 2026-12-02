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


if __name__ == "__main__":
    unittest.main()
