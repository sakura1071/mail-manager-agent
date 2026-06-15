import json
import tempfile
import unittest
from pathlib import Path

from app.graph import run_163_mail_agent, run_management_agent
from app.models import Message
from app.tools.llm_enhancer import DEFAULT_MAIL_REPORT_BODY_CHARS, DEFAULT_MAIL_REPORT_CHUNK_SIZE, LLMMailReportTool
from app.tools.mail_reporter import CATEGORY_LABELS


class FakeLLMClient:
    is_configured = True

    def chat_json(self, messages, temperature=0.1, max_tokens=2000):
        text = messages[-1]["content"]
        if "Extract todos" in text:
            return {
                "todos": [
                    {
                        "message_id": "m1",
                        "title": "Review customer proposal",
                        "detail": "Review the proposal and send risks.",
                        "priority": "high",
                        "priority_reason": "LLM detected deadline",
                        "due_date": "2026-06-12",
                        "raw_text": "Please review today.",
                    }
                ]
            }
        return {
            "emails": [
                {
                    "message_id": "m1",
                    "category": "work",
                    "confidence": 0.9,
                    "value_score": 4,
                    "is_valuable": True,
                    "summary": "客户方案需要今天完成评审并同步风险。",
                    "reasons": ["work context"],
                }
            ]
        }


class FakeFetcher:
    def run(self, **kwargs):
        return [
            Message(
                message_id="m1",
                sender="pm@example.com",
                subject="Proposal review",
                body="Please review the customer proposal today and send risks.",
                received_at="2026-06-12T09:00:00+08:00",
            )
        ]


class MisclassifyingMarketingLLMClient:
    is_configured = True

    def chat_json(self, messages, temperature=0.1, max_tokens=2000):
        text = messages[-1]["content"]
        if "Extract todos" in text:
            return {"todos": []}
        return {
            "emails": [
                {
                    "message_id": "prime-day",
                    "category": "security",
                    "confidence": 0.9,
                    "value_score": 5,
                    "is_valuable": True,
                    "summary": "LLM 将营销邮件判断为账号安全邮件。",
                    "reasons": ["mentions store ban"],
                }
            ]
        }


class MarketingFetcher:
    def run(self, **kwargs):
        return [
            Message(
                message_id="prime-day",
                sender="marketing@example.com",
                subject="Prime Day countdown: avoid store bans before your big sales plan",
                body=(
                    "Dear cross-border seller, Prime Day is coming. Listing, ads, "
                    "promotion plans and explosive sales are ready. Buy this service now."
                ),
                received_at="2026-06-09T10:56:03+08:00",
            )
        ]


class FailingLLMClient:
    is_configured = True

    def chat_json(self, messages, temperature=0.1, max_tokens=2000):
        raise RuntimeError("llm offline")


class BatchAwareLLMClient:
    is_configured = True

    def __init__(self):
        self.batch_sizes = []
        self.body_lengths = []

    def chat_json(self, messages, temperature=0.1, max_tokens=2000):
        content = messages[-1]["content"]
        payload = json.loads(content.split("Emails: ", 1)[1])
        self.batch_sizes.append(len(payload))
        self.body_lengths.extend(len(item["body"]) for item in payload)
        return {
            "emails": [
                {
                    "message_id": item["message_id"],
                    "category": "notification",
                    "confidence": 0.8,
                    "value_score": 1,
                    "is_valuable": False,
                    "summary": "Batch processed.",
                    "reasons": ["batch test"],
                }
                for item in payload
            ]
        }


class LLMEnhancerTests(unittest.TestCase):
    def test_workflow_uses_llm_todo_extraction(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            result = run_management_agent(
                [
                    {
                        "message_id": "m1",
                        "sender": "pm@example.com",
                        "subject": "Proposal review",
                        "body": "Please review the customer proposal today.",
                    }
                ],
                memory_path=root / "memory.json",
                task_output_path=root / "tasks.jsonl",
                summary_output_dir=root / "summaries",
                reference_date="2026-06-12",
                enable_llm=True,
                llm_client=FakeLLMClient(),
            )

        self.assertEqual(len(result["tasks"]), 1)
        self.assertEqual(result["tasks"][0]["title"], "Review customer proposal")
        self.assertEqual(result["errors"], [])

    def test_163_mail_agent_uses_llm_mail_report(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            result = run_163_mail_agent(
                email_address="user@163.com",
                password="auth-code",
                date_from="2026-06-12",
                date_to="2026-06-12",
                fetcher=FakeFetcher(),
                memory_path=root / "memory.json",
                task_output_path=root / "tasks.jsonl",
                summary_output_dir=root / "summaries",
                generate_mail_report=True,
                report_formats=["txt"],
                report_output_dir=root / "reports",
                enable_llm=True,
                llm_client=FakeLLMClient(),
            )
            report_exists = Path(result["mail_report"]["export_paths"]["txt"]).exists()

        self.assertEqual(result["mail_report"]["valuable_messages"], 1)
        self.assertEqual(result["mail_report"]["classifications"][0]["category"], "work")
        self.assertTrue(report_exists)

    def test_llm_mail_report_trusts_llm_classification_without_rule_override(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            result = run_163_mail_agent(
                email_address="user@163.com",
                password="auth-code",
                date_from="2026-06-09",
                date_to="2026-06-09",
                fetcher=MarketingFetcher(),
                memory_path=root / "memory.json",
                task_output_path=root / "tasks.jsonl",
                summary_output_dir=root / "summaries",
                generate_mail_report=True,
                report_formats=["txt"],
                report_output_dir=root / "reports",
                enable_llm=True,
                llm_client=MisclassifyingMarketingLLMClient(),
            )

        classification = result["mail_report"]["classifications"][0]
        self.assertEqual(classification["category"], "security")
        self.assertEqual(classification["category_label"], CATEGORY_LABELS["security"])
        self.assertTrue(classification["is_valuable"])
        self.assertEqual(len(result["mail_report"]["valuable_summaries"]), 1)

    def test_llm_failure_raises_when_fallback_disabled(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            with self.assertRaisesRegex(RuntimeError, "fallback_to_rules=false"):
                run_management_agent(
                    [
                        {
                            "message_id": "m1",
                            "sender": "pm@example.com",
                            "subject": "Action needed",
                            "body": "TODO: submit the launch checklist today.",
                        }
                    ],
                    memory_path=root / "memory.json",
                    task_output_path=root / "tasks.jsonl",
                    summary_output_dir=root / "summaries",
                    reference_date="2026-06-12",
                    enable_llm=True,
                    fallback_to_rules=False,
                    llm_client=FailingLLMClient(),
                )

    def test_llm_failure_can_fallback_when_enabled(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            result = run_management_agent(
                [
                    {
                        "message_id": "m1",
                        "sender": "pm@example.com",
                        "subject": "Action needed",
                        "body": "TODO: submit the launch checklist today.",
                    }
                ],
                memory_path=root / "memory.json",
                task_output_path=root / "tasks.jsonl",
                summary_output_dir=root / "summaries",
                reference_date="2026-06-12",
                enable_llm=True,
                fallback_to_rules=True,
                llm_client=FailingLLMClient(),
            )

        self.assertEqual(len(result["tasks"]), 1)
        self.assertTrue(result["errors"])
        self.assertIn("fallback_to_rules=true", result["errors"][0])

    def test_llm_mail_report_uses_small_batches(self):
        client = BatchAwareLLMClient()
        messages = [
            Message(
                message_id=f"m{index}",
                sender="sender@example.com",
                subject=f"Message {index}",
                body="A" * (DEFAULT_MAIL_REPORT_BODY_CHARS + 300),
            )
            for index in range(DEFAULT_MAIL_REPORT_CHUNK_SIZE * 2 + 1)
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            report = LLMMailReportTool(client, temp_dir).run(
                messages,
                date_from="2026-06-12",
                date_to="2026-06-12",
                export_formats=["txt"],
                output_dir=temp_dir,
            )

        self.assertEqual(report.total_messages, len(messages))
        self.assertEqual(max(client.batch_sizes), DEFAULT_MAIL_REPORT_CHUNK_SIZE)
        self.assertEqual(client.batch_sizes, [DEFAULT_MAIL_REPORT_CHUNK_SIZE, DEFAULT_MAIL_REPORT_CHUNK_SIZE, 1])
        self.assertTrue(all(length <= DEFAULT_MAIL_REPORT_BODY_CHARS for length in client.body_lengths))


if __name__ == "__main__":
    unittest.main()
