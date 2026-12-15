import tempfile
import unittest
from pathlib import Path

from elo_checkpoints import ApprovalCheckpointStore


class ApprovalCheckpointStoreTests(unittest.TestCase):
    def test_pending_checkpoint_survives_store_recreation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "approvals.sqlite3"
            first = ApprovalCheckpointStore(path)
            saved = first.save_pending("create_document", {"name": "brief.docx"}, "Criar brief")

            loaded = ApprovalCheckpointStore(path).get(saved.id)

            self.assertIsNotNone(loaded)
            self.assertEqual(loaded.status, "pending")
            self.assertEqual(loaded.args, {"name": "brief.docx"})

    def test_decision_is_atomic_and_only_applies_once(self):
        with tempfile.TemporaryDirectory() as directory:
            store = ApprovalCheckpointStore(Path(directory) / "approvals.sqlite3")
            saved = store.save_pending("create_document", {}, "Criar brief")

            approved = store.decide(saved.id, "approved")

            self.assertEqual(approved.status, "approved")
            self.assertIsNone(store.decide(saved.id, "rejected"))

    def test_expired_checkpoint_cannot_be_approved(self):
        with tempfile.TemporaryDirectory() as directory:
            store = ApprovalCheckpointStore(Path(directory) / "approvals.sqlite3")
            saved = store.save_pending("create_document", {}, "Criar brief", ttl_seconds=5, now=100)

            self.assertIsNone(store.decide(saved.id, "approved", now=105))
            self.assertEqual(store.get(saved.id).status, "expired")
            self.assertEqual(store.list_pending(now=105), [])

    def test_rejects_invalid_decision_and_oversized_arguments(self):
        with tempfile.TemporaryDirectory() as directory:
            store = ApprovalCheckpointStore(Path(directory) / "approvals.sqlite3")
            with self.assertRaises(ValueError):
                store.save_pending("bad tool name", {}, "Resumo")
            with self.assertRaises(ValueError):
                store.save_pending("create_document", {"data": "x" * 50000}, "Resumo")
            saved = store.save_pending("create_document", {}, "Criar brief")
            with self.assertRaises(ValueError):
                store.decide(saved.id, "maybe")


if __name__ == "__main__":
    unittest.main()
