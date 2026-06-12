import tempfile
import unittest
from pathlib import Path

from app.memory import MemoryStore


class MemoryStoreTests(unittest.TestCase):
    def test_marks_processed_messages_and_merges_preferences(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            memory = MemoryStore(Path(temp_dir) / "memory.json")

            preferences = memory.update_preferences(
                {
                    "default_owner": "alice",
                    "priority_keywords": {"high": ["CEO"]},
                }
            )
            memory.mark_messages_processed(["m1", "m1", "m2"])

            loaded = memory.load()

        self.assertEqual(preferences["default_owner"], "alice")
        self.assertEqual(preferences["priority_keywords"]["high"], ["CEO"])
        self.assertEqual(loaded["processed_message_ids"], ["m1", "m2"])


if __name__ == "__main__":
    unittest.main()

