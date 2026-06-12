import unittest
from datetime import date

from app.tools.email_parser import EmailParserTool


class EmailParserToolTests(unittest.TestCase):
    def test_extracts_action_items_and_skips_no_action_notice(self):
        parser = EmailParserTool()
        messages = [
            {
                "message_id": "m1",
                "sender": "pm@example.com",
                "subject": "报价评审安排",
                "body": "请在今天下班前完成新版报价评审。仅供参考：无需处理旧版附件。",
                "channel": "email",
            },
            {
                "message_id": "m2",
                "sender": "ops@example.com",
                "subject": "FYI",
                "body": "No action required. This is just a status note.",
                "channel": "email",
            },
        ]

        todos = parser.run(messages, reference_date=date(2026, 6, 11))

        self.assertEqual(len(todos), 1)
        self.assertEqual(todos[0].priority, "high")
        self.assertEqual(todos[0].due_date, "2026-06-11")
        self.assertIn("报价评审", todos[0].title)

    def test_sorts_high_priority_before_medium(self):
        parser = EmailParserTool()
        messages = [
            {
                "message_id": "m1",
                "body": "TODO: 明天提交上线检查清单。请在今天下班前确认回滚负责人。",
            }
        ]

        todos = parser.run(messages, reference_date=date(2026, 6, 11))

        self.assertGreaterEqual(len(todos), 2)
        self.assertEqual(todos[0].priority, "high")
        self.assertIn("今天", todos[0].raw_text)


if __name__ == "__main__":
    unittest.main()

