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

    def test_clear_runtime_memory_keeps_preferences_by_default(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            memory = MemoryStore(Path(temp_dir) / "memory.json")
            memory.update_preferences({"default_owner": "alice"})
            memory.mark_messages_processed(["m1", "m2"])
            memory.add_task_history([{"task_id": "t1"}])
            memory.add_summary({"date": "2026-06-13"})

            result = memory.clear()
            loaded = memory.load()

        self.assertEqual(result["before"]["processed_message_ids"], 2)
        self.assertEqual(result["after"]["processed_message_ids"], 0)
        self.assertEqual(loaded["processed_message_ids"], [])
        self.assertEqual(loaded["task_history"], [])
        self.assertEqual(loaded["daily_summaries"], [])
        self.assertEqual(loaded["preferences"]["default_owner"], "alice")

    def test_clear_can_reset_preferences(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            memory = MemoryStore(Path(temp_dir) / "memory.json")
            memory.update_preferences({"default_owner": "alice"})

            result = memory.clear(
                clear_processed=False,
                clear_task_history=False,
                clear_summaries=False,
                reset_preferences=True,
            )
            loaded = memory.load()

        self.assertTrue(result["cleared"]["preferences"])
        self.assertEqual(loaded["preferences"]["default_owner"], "me")


if __name__ == "__main__":
    unittest.main()
