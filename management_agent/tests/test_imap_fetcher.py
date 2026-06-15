import unittest
import tempfile
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import format_datetime
from pathlib import Path

from app.graph import run_163_mail_agent
from app.tools.imap_fetcher import (
    IMAP163MailFetcherTool,
    extract_message_body,
    normalize_date_range,
    repair_mojibake,
    to_imap_date,
)


def build_raw_email(subject, body, message_id="<m1@example.com>"):
    message = EmailMessage()
    message["From"] = "pm@example.com"
    message["To"] = "user@163.com"
    message["Subject"] = subject
    message["Date"] = format_datetime(
        datetime(2026, 6, 12, 9, 30, tzinfo=timezone(timedelta(hours=8)))
    )
    message["Message-ID"] = message_id
    message.set_content(body)
    return message.as_bytes()


class FakeIMAP:
    instances = []

    def __init__(self, host, port):
        self.host = host
        self.port = port
        self.search_args = None
        self.selected_mailbox = None
        self.client_id = None
        self.raw_messages = {
            b"101": build_raw_email(
                "客户方案评审",
                "请在今天下班前完成客户方案评审，并同步风险点。",
            )
        }
        FakeIMAP.instances.append(self)

    def login(self, email_address, password):
        self.email_address = email_address
        self.password = password
        return "OK", [b"logged in"]

    def select(self, mailbox, readonly=True):
        self.selected_mailbox = mailbox
        self.readonly = readonly
        return "OK", [b"1"]

    def xatom(self, command, *args):
        self.client_id = (command, args)
        return "OK", [b"id accepted"]

    def list(self):
        return "OK", [b'(\\HasNoChildren) "/" "INBOX"']

    def uid(self, command, *args):
        command = command.lower()
        if command == "search":
            self.search_args = args
            return "OK", [b"101"]
        if command == "fetch":
            uid = args[0]
            return "OK", [(b"101 (RFC822 {1}", self.raw_messages[uid]), b")"]
        raise AssertionError(f"Unexpected IMAP command: {command}")

    def logout(self):
        self.logged_out = True
        return "BYE", [b"logout"]


class IMAP163MailFetcherToolTests(unittest.TestCase):
    def setUp(self):
        FakeIMAP.instances = []

    def test_fetches_messages_with_inclusive_date_range(self):
        fetcher = IMAP163MailFetcherTool(imap_factory=FakeIMAP)

        messages = fetcher.run(
            email_address="user@163.com",
            password="auth-code",
            date_from="2026-06-12",
            date_to="2026-06-12",
        )

        client = FakeIMAP.instances[0]
        self.assertEqual(client.host, "imap.163.com")
        self.assertEqual(client.port, 993)
        self.assertEqual(client.client_id[0], "ID")
        self.assertEqual(client.selected_mailbox, "INBOX")
        self.assertEqual(
            client.search_args,
            (None, "SINCE", "12-Jun-2026", "BEFORE", "13-Jun-2026"),
        )
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0].subject, "客户方案评审")
        self.assertIn("今天下班前", messages[0].body)
        self.assertEqual(messages[0].metadata["provider"], "netease_163")

    def test_run_163_mail_agent_reuses_existing_workflow(self):
        fetcher = IMAP163MailFetcherTool(imap_factory=FakeIMAP)

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            result = run_163_mail_agent(
                email_address="user@163.com",
                password="auth-code",
                date_from="2026-06-12",
                date_to="2026-06-12",
                fetcher=fetcher,
                memory_path=root / "memory.json",
                task_output_path=root / "tasks.jsonl",
                summary_output_dir=root / "summaries",
                generate_mail_report=False,
                enable_llm=False,
            )

        self.assertEqual(result["mail_fetch"]["fetched_messages"], 1)
        self.assertEqual(result["new_messages"], 1)
        self.assertEqual(len(result["tasks"]), 1)
        self.assertEqual(result["tasks"][0]["priority"], "high")

    def test_date_helpers(self):
        date_range = normalize_date_range("2026-06-10", "2026-06-12")

        self.assertEqual(date_range.date_from.isoformat(), "2026-06-10")
        self.assertEqual(date_range.date_to.isoformat(), "2026-06-12")
        self.assertEqual(to_imap_date(date_range.date_from), "10-Jun-2026")

    def test_select_mailbox_falls_back_from_examine_to_select(self):
        class SelectFallbackIMAP(FakeIMAP):
            def __init__(self, host, port):
                super().__init__(host, port)
                self.select_calls = []

            def select(self, mailbox, readonly=True):
                self.select_calls.append((mailbox, readonly))
                if readonly:
                    return "NO", [b"EXAMINE not supported"]
                self.selected_mailbox = mailbox
                return "OK", [b"1"]

        fetcher = IMAP163MailFetcherTool(imap_factory=SelectFallbackIMAP)

        messages = fetcher.run(
            email_address="user@163.com",
            password="auth-code",
            date_from="2026-06-12",
            date_to="2026-06-12",
        )

        client = FakeIMAP.instances[0]
        self.assertEqual(client.select_calls[:2], [("INBOX", True), ("INBOX", False)])
        self.assertEqual(len(messages), 1)

    def test_unsafe_login_returns_actionable_error(self):
        class UnsafeLoginIMAP(FakeIMAP):
            def select(self, mailbox, readonly=True):
                return "NO", [b"EXAMINE Unsafe Login. Please contact kefu@188.com for help"]

        fetcher = IMAP163MailFetcherTool(imap_factory=UnsafeLoginIMAP)

        with self.assertRaisesRegex(RuntimeError, "NetEase 163 IMAP rejected"):
            fetcher.run(
                email_address="user@163.com",
                password="auth-code",
                date_from="2026-06-12",
                date_to="2026-06-12",
            )

    def test_repairs_common_utf8_latin1_mojibake(self):
        self.assertEqual(repair_mojibake("ç½æé®ç®±"), "网易邮箱")


    def test_html_body_strips_style_media_and_images(self):
        message = EmailMessage()
        message.set_content(
            """
            <html>
              <head>
                <style>
                  @media screen and (min-width:750px) {
                    div.ntes-edm-desktop { display: block!important }
                    div.ntes-edm-mobile { display: none }
                  }
                </style>
              </head>
              <body>
                <img src="cid:logo">
                <div>Please review the customer proposal today.</div>
              </body>
            </html>
            """,
            subtype="html",
        )

        body = extract_message_body(message)

        self.assertIn("Please review the customer proposal today.", body)
        self.assertNotIn("@media", body)
        self.assertNotIn("display:", body)
        self.assertNotIn("ntes-edm", body)


if __name__ == "__main__":
    unittest.main()
