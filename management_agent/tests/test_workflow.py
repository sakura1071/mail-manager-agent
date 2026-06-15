import tempfile
import unittest
from pathlib import Path

from app.graph import run_management_agent


class WorkflowTests(unittest.TestCase):
    def test_full_workflow_creates_tasks_summary_and_is_idempotent(self):
        messages = [
            {
                "message_id": "m1",
                "sender": "pm@example.com",
                "subject": "报价评审安排",
                "body": "请在今天下班前完成新版报价评审。",
            },
            {
                "message_id": "m2",
                "sender": "ops@example.com",
                "subject": "上线准备",
                "body": "TODO: 明天提交上线检查清单。",
            },
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            memory_path = root / "memory.json"
            task_path = root / "tasks.jsonl"
            summary_dir = root / "summaries"

            first = run_management_agent(
                messages,
                memory_path=memory_path,
                task_output_path=task_path,
                summary_output_dir=summary_dir,
                reference_date="2026-06-11",
                enable_llm=False,
            )
            second = run_management_agent(
                messages,
                memory_path=memory_path,
                task_output_path=task_path,
                summary_output_dir=summary_dir,
                reference_date="2026-06-11",
                enable_llm=False,
            )

            task_lines = task_path.read_text(encoding="utf-8").splitlines()
            summary_path = Path(first["summary"]["summary_path"])
            summary_exists = summary_path.exists()

        self.assertEqual(first["new_messages"], 2)
        self.assertEqual(len(first["tasks"]), 2)
        self.assertEqual(second["new_messages"], 0)
        self.assertEqual(len(second["tasks"]), 0)
        self.assertEqual(len(task_lines), 2)
        self.assertTrue(summary_exists)


if __name__ == "__main__":
    unittest.main()
