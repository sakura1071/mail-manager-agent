import tempfile
import unittest
from pathlib import Path

from app.models import Message
from app.tools.mail_reporter import MailReportTool, compact_summary


class MailReportToolTests(unittest.TestCase):
    def test_classifies_common_mail_categories(self):
        tool = MailReportTool()
        messages = [
            Message(
                message_id="work-1",
                sender="pm@example.com",
                subject="客户项目评审",
                body="请今天完成项目方案评审，并同步风险。",
            ),
            Message(
                message_id="job-1",
                sender="hr@example.com",
                subject="面试邀请",
                body="您的简历已通过筛选，请参加下周面试。",
            ),
            Message(
                message_id="spam-1",
                sender="marketing@example.com",
                subject="限时优惠",
                body="点击领取优惠券，退订请点击 unsubscribe。",
            ),
        ]

        categories = [tool.classify(message).category for message in messages]

        self.assertEqual(categories, ["work", "job", "spam"])

    def test_prime_day_store_ban_campaign_is_spam_not_security(self):
        tool = MailReportTool()
        message = Message(
            message_id="prime-day",
            sender="跨境电商运营专家 <kuajing@service.netease.com>",
            subject="Prime Day冲刺倒计时，别让店铺封号毁了你的爆单计划！",
            body="亲爱的跨境卖家，Prime会员日倒计时，备货、Listing、广告、促销方案全部就位。",
            received_at="2026-06-09T10:56:03+08:00",
        )

        classification = tool.classify(message)
        report = tool.run(
            [message],
            date_from="2026-06-09",
            date_to="2026-06-09",
            export_formats=["txt"],
        )

        self.assertEqual(classification.category, "spam")
        self.assertFalse(classification.is_valuable)
        self.assertEqual(report.valuable_summaries, [])

    def test_generates_report_and_exports_txt_and_xls(self):
        tool = MailReportTool()
        messages = [
            Message(
                message_id="work-1",
                sender="pm@example.com",
                subject="客户项目评审",
                body="请今天完成项目方案评审，并同步风险。会议前需要准备报价。",
                received_at="2026-06-12T09:00:00+08:00",
            ),
            Message(
                message_id="spam-1",
                sender="marketing@example.com",
                subject="限时优惠",
                body="点击领取优惠券，退订请点击 unsubscribe。",
                received_at="2026-06-12T10:00:00+08:00",
            ),
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            report = tool.run(
                messages,
                date_from="2026-06-12",
                date_to="2026-06-12",
                export_formats=["txt", "xls"],
                output_dir=temp_dir,
            )
            txt_path = Path(report.export_paths["txt"])
            xls_path = Path(report.export_paths["xls"])

            txt_content = txt_path.read_text(encoding="utf-8")
            xls_content = xls_path.read_text(encoding="utf-8")

        self.assertEqual(report.total_messages, 2)
        self.assertEqual(report.valuable_messages, 1)
        self.assertEqual(report.category_counts["work"], 1)
        self.assertEqual(report.category_counts["spam"], 1)
        self.assertIn("客户项目评审", txt_content)
        self.assertIn("<table>", xls_content)

    def test_compact_summary_limits_length(self):
        summary = compact_summary("第一句很重要。第二句也重要。第三句不用进入摘要。", max_chars=30)

        self.assertIn("第一句", summary)
        self.assertIn("第二句", summary)

    def test_compact_summary_filters_css_noise(self):
        summary = compact_summary(
            "@media screen and (min-width:750px) { "
            "div.ntes-edm-desktop { display: block!important } "
            "div.ntes-edm-mobile { display: none } "
            "} Please review the proposal today."
        )

        self.assertIn("Please review the proposal today", summary)
        self.assertNotIn("@media", summary)
        self.assertNotIn("display:", summary)


if __name__ == "__main__":
    unittest.main()
