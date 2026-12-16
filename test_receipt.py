import os
import stat
import tempfile
import unittest

from receipt import ack_matches, decide_receipt


class ReceiptTests(unittest.TestCase):
    def test_record_then_duplicate_retry(self):
        index = {}
        envelope = {"id": "m1", "type": "message", "ack_requested": True}
        action, key, _ = decide_receipt(index, "peer", envelope, "hello")
        self.assertEqual(action, "record")
        action, key2, _ = decide_receipt(index, "peer", envelope, "hello")
        self.assertEqual(action, "duplicate_retry")
        self.assertEqual(key, key2)

    def test_same_id_different_content_conflict(self):
        index = {}
        envelope = {"id": "m1", "type": "message"}
        decide_receipt(index, "peer", envelope, "hello")
        action, _, _ = decide_receipt(index, "peer", envelope, "changed")
        self.assertEqual(action, "conflict")

    def test_ack_matches_peer_and_id(self):
        ack = {"from": "peer", "ack_id": "m1"}
        self.assertTrue(ack_matches(ack, "peer", "m1"))
        self.assertFalse(ack_matches(ack, "other", "m1"))
        self.assertFalse(ack_matches(ack, "peer", "m2"))

    def test_secure_create_mode_0600(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "inbox.jsonl")
            old_umask = os.umask(0o077)
            try:
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
                with os.fdopen(fd, "a") as handle:
                    handle.write("secret\n")
            finally:
                os.umask(old_umask)
            self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)


if __name__ == "__main__":
    unittest.main()
