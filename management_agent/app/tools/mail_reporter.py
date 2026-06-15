"""Mail classification, summarization, and export tool."""

from __future__ import annotations

import html
import re
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from ..models import MailBriefSummary, MailClassification, MailDigestReport, Message
from ..text_cleaning import sanitize_visible_text


BASE_DIR = Path(__file__).resolve().parents[2]
DEFAULT_REPORT_DIR = BASE_DIR / "data" / "mail_reports"

CATEGORY_LABELS = {
    "work": "工作邮件",
    "job": "求职/招聘邮件",
    "spam": "垃圾/营销邮件",
    "security": "账号安全邮件",
    "finance": "财务/账单邮件",
    "notification": "通知邮件",
    "personal": "个人邮件",
    "other": "其他邮件",
}

CATEGORY_KEYWORDS = {
    "spam": [
        "促销",
        "优惠",
        "广告",
        "中奖",
        "贷款",
        "红包",
        "点击领取",
        "退订",
        "爆单",
        "大促",
        "会员日",
        "prime day",
        "跨境卖家",
        "跨境电商",
        "listing",
        "店铺封号",
        "冲刺倒计时",
        "unsubscribe",
        "promotion",
        "coupon",
        "deal",
        "casino",
        "lottery",
        "marketing",
    ],
    "job": [
        "简历",
        "招聘",
        "面试",
        "职位",
        "投递",
        "offer",
        "候选人",
        "猎头",
        "resume",
        "interview",
        "job",
        "career",
        "recruit",
        "candidate",
    ],
    "work": [
        "项目",
        "会议",
        "需求",
        "客户",
        "报价",
        "上线",
        "评审",
        "任务",
        "审批",
        "合同",
        "日报",
        "周报",
        "交付",
        "请",
        "需要",
        "todo",
        "action",
        "meeting",
        "project",
        "client",
        "review",
        "deadline",
    ],
    "security": [
        "账号安全",
        "登录",
        "安全",
        "验证码",
        "密码",
        "风险",
        "设备",
        "封号",
        "security",
        "verify",
        "verification",
        "password",
        "login",
    ],
    "finance": [
        "账单",
        "发票",
        "付款",
        "支付",
        "报销",
        "订单",
        "invoice",
        "bill",
        "payment",
        "receipt",
        "expense",
        "order",
    ],
    "notification": [
        "通知",
        "提醒",
        "订阅",
        "系统",
        "公告",
        "newsletter",
        "notification",
        "alert",
        "notice",
        "digest",
    ],
    "personal": [
        "家人",
        "朋友",
        "聚会",
        "生日",
        "旅行",
        "personal",
        "family",
        "friend",
    ],
}

VALUABLE_CATEGORIES = {"work", "job", "security", "finance", "personal"}
LOW_VALUE_SENDERS = ["noreply", "no-reply", "newsletter", "marketing"]
MARKETING_SENDER_HINTS = ["marketing", "newsletter", "promotion", "跨境", "运营专家", "电商"]
TRUSTED_SECURITY_SENDERS = ["safe@service.netease.com", "security@", "account-security"]


class MailReportTool:
    name = "mail_reporter"

    def __init__(self, default_output_dir: Optional[str | Path] = None) -> None:
        self.default_output_dir = Path(default_output_dir or DEFAULT_REPORT_DIR)

    def run(
        self,
        messages: Iterable[Message],
        date_from: str,
        date_to: str,
        export_formats: Optional[List[str]] = None,
        output_dir: Optional[str | Path] = None,
    ) -> MailDigestReport:
        messages = list(messages)
        classifications = [self.classify(message) for message in messages]
        summaries = [
            self.summarize(message, classification)
            for message, classification in zip(messages, classifications)
            if classification.is_valuable
        ]
        category_counts = dict(Counter(item.category for item in classifications))
        for category in CATEGORY_LABELS:
            category_counts.setdefault(category, 0)

        overview = self._overview(
            date_from=date_from,
            date_to=date_to,
            total=len(messages),
            category_counts=category_counts,
            summaries=summaries,
        )
        report = MailDigestReport(
            date_from=date_from,
            date_to=date_to,
            total_messages=len(messages),
            valuable_messages=len(summaries),
            category_counts=category_counts,
            overview=overview,
            classifications=[item.to_dict() for item in classifications],
            valuable_summaries=[item.to_dict() for item in summaries],
            export_paths={},
        )
        report.export_paths = self.export(report, export_formats or ["txt"], output_dir)
        return report

    def classify(self, message: Message) -> MailClassification:
        text = normalize_text(" ".join([message.sender, message.subject, message.body]))
        scores: Dict[str, int] = {}
        reasons: Dict[str, List[str]] = {}

        for category, keywords in CATEGORY_KEYWORDS.items():
            matched = [keyword for keyword in keywords if keyword.lower() in text]
            if matched:
                scores[category] = len(matched)
                reasons[category] = matched[:5]

        spam_detected, spam_reasons = detect_marketing_spam(message)
        if spam_detected:
            category = "spam"
            confidence = 0.95
            matched_reasons = spam_reasons
        elif not scores:
            category = "other"
            confidence = 0.35
            matched_reasons = ["no strong category keywords"]
        else:
            category = max(scores, key=lambda item: (scores[item], _category_priority(item)))
            confidence = min(0.95, 0.45 + scores[category] * 0.12)
            matched_reasons = [f"matched: {', '.join(reasons[category])}"]

        value_score = self._value_score(message, category, scores)
        if category == "spam":
            value_score = min(value_score, -2)
        is_valuable = value_score >= 2
        return MailClassification(
            message_id=message.message_id,
            category=category,
            category_label=CATEGORY_LABELS[category],
            confidence=round(confidence, 2),
            value_score=value_score,
            is_valuable=is_valuable,
            reasons=matched_reasons,
        )

    def summarize(
        self,
        message: Message,
        classification: MailClassification,
    ) -> MailBriefSummary:
        source_text = clean_body(message.body) or message.subject
        summary = compact_summary(source_text)
        if message.subject and message.subject not in summary:
            summary = f"{message.subject}：{summary}"
        return MailBriefSummary(
            message_id=message.message_id,
            subject=message.subject,
            sender=message.sender,
            received_at=message.received_at,
            category=classification.category,
            category_label=classification.category_label,
            is_valuable=classification.is_valuable,
            summary=summary,
            value_score=classification.value_score,
        )

    def export(
        self,
        report: MailDigestReport,
        export_formats: List[str],
        output_dir: Optional[str | Path] = None,
    ) -> Dict[str, str]:
        target_dir = Path(output_dir or self.default_output_dir)
        target_dir.mkdir(parents=True, exist_ok=True)
        paths: Dict[str, str] = {}
        safe_range = f"{report.date_from}_to_{report.date_to}"

        for export_format in export_formats:
            normalized = export_format.lower().lstrip(".")
            if normalized == "txt":
                path = target_dir / f"mail_digest_{safe_range}.txt"
                path.write_text(self._to_text(report), encoding="utf-8")
                paths["txt"] = str(path)
            elif normalized in {"xls", "excel"}:
                path = target_dir / f"mail_digest_{safe_range}.xls"
                path.write_text(self._to_excel_html(report), encoding="utf-8")
                paths["xls"] = str(path)
            else:
                raise ValueError("export_formats only supports txt and xls")
        return paths

    @staticmethod
    def _value_score(
        message: Message,
        category: str,
        scores: Dict[str, int],
    ) -> int:
        score = 0
        if category in VALUABLE_CATEGORIES:
            score += 2
        if category == "notification":
            score += 1
        if category == "spam":
            score -= 3

        text = normalize_text(" ".join([message.sender, message.subject, message.body]))
        if any(keyword in text for keyword in ["请", "需要", "todo", "action", "截止", "尽快", "asap"]):
            score += 2
        if scores.get("security", 0) or scores.get("finance", 0):
            score += 1
        if any(sender in message.sender.lower() for sender in LOW_VALUE_SENDERS):
            score -= 1
        return score

    @staticmethod
    def _overview(
        date_from: str,
        date_to: str,
        total: int,
        category_counts: Dict[str, int],
        summaries: List[MailBriefSummary],
    ) -> str:
        top_categories = [
            f"{CATEGORY_LABELS[category]} {count} 封"
            for category, count in sorted(
                category_counts.items(),
                key=lambda item: item[1],
                reverse=True,
            )
            if count
        ][:4]
        key_subjects = [summary.subject or summary.summary[:30] for summary in summaries[:5]]
        overview = (
            f"{date_from} 至 {date_to} 共读取 {total} 封邮件，"
            f"其中识别出 {len(summaries)} 封有价值邮件。"
        )
        if top_categories:
            overview += "主要类别包括：" + "、".join(top_categories) + "。"
        if key_subjects:
            overview += "重点关注：" + "；".join(key_subjects) + "。"
        return overview

    @staticmethod
    def _to_text(report: MailDigestReport) -> str:
        lines = [
            f"邮件区间摘要：{report.date_from} 至 {report.date_to}",
            "",
            report.overview,
            "",
            "分类统计：",
        ]
        for category, count in report.category_counts.items():
            if count:
                lines.append(f"- {CATEGORY_LABELS[category]}：{count}")
        lines.extend(["", "有价值邮件摘要："])
        if not report.valuable_summaries:
            lines.append("- 暂无有价值邮件")
        for item in report.valuable_summaries:
            lines.append(
                f"- [{item['category_label']}] {item['subject']} | {item['sender']} | {item['summary']}"
            )
        lines.append("")
        return "\n".join(lines)

    @staticmethod
    def _to_excel_html(report: MailDigestReport) -> str:
        stat_rows = "\n".join(
            f"<tr><td>{html.escape(CATEGORY_LABELS[category])}</td><td>{count}</td></tr>"
            for category, count in report.category_counts.items()
            if count
        )
        summary_rows = "\n".join(
            "<tr>"
            f"<td>{html.escape(item['category_label'])}</td>"
            f"<td>{html.escape(item['subject'])}</td>"
            f"<td>{html.escape(item['sender'])}</td>"
            f"<td>{html.escape(item.get('received_at') or '')}</td>"
            f"<td>{html.escape(item['summary'])}</td>"
            "</tr>"
            for item in report.valuable_summaries
        )
        return f"""<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <style>
    body {{ font-family: "Microsoft YaHei", Arial, sans-serif; }}
    table {{ border-collapse: collapse; width: 100%; }}
    th, td {{ border: 1px solid #999; padding: 6px; vertical-align: top; }}
    th {{ background: #f2f2f2; }}
  </style>
</head>
<body>
  <h1>邮件区间摘要：{html.escape(report.date_from)} 至 {html.escape(report.date_to)}</h1>
  <p>{html.escape(report.overview)}</p>
  <h2>分类统计</h2>
  <table>
    <tr><th>分类</th><th>数量</th></tr>
    {stat_rows}
  </table>
  <h2>有价值邮件摘要</h2>
  <table>
    <tr><th>分类</th><th>主题</th><th>发件人</th><th>时间</th><th>摘要</th></tr>
    {summary_rows}
  </table>
</body>
</html>
"""


def detect_marketing_spam(message: Message) -> Tuple[bool, List[str]]:
    text = normalize_text(" ".join([message.sender, message.subject, message.body]))
    sender = normalize_text(message.sender)

    if any(trusted in sender for trusted in TRUSTED_SECURITY_SENDERS):
        return False, []

    matched_spam = [keyword for keyword in CATEGORY_KEYWORDS["spam"] if keyword.lower() in text]
    matched_sender = [hint for hint in MARKETING_SENDER_HINTS if hint.lower() in sender]
    has_security_only_terms = any(keyword in text for keyword in ["封号", "账号", "风险", "安全"])

    if len(matched_spam) >= 2:
        return True, [f"marketing/spam signals: {', '.join(matched_spam[:5])}"]
    if matched_sender and matched_spam:
        return True, [f"marketing sender plus spam signal: {', '.join((matched_sender + matched_spam)[:5])}"]
    if "prime day" in text and any(keyword in text for keyword in ["爆单", "跨境", "卖家", "大促"]):
        return True, ["Prime Day campaign language"]
    if has_security_only_terms and any(keyword in text for keyword in ["爆单", "促销", "会员日", "大促", "listing"]):
        return True, ["security words used in marketing context"]
    return False, []


def _category_priority(category: str) -> int:
    priorities = {
        "spam": 80,
        "work": 70,
        "job": 65,
        "security": 60,
        "finance": 55,
        "notification": 40,
        "personal": 30,
        "other": 0,
    }
    return priorities.get(category, 0)


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").lower())


def clean_body(text: str) -> str:
    cleaned = sanitize_visible_text(text or "")
    cleaned = re.sub(r"https?://\S+", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def compact_summary(text: str, max_chars: int = 180) -> str:
    cleaned = clean_body(text)
    if not cleaned:
        return "该邮件未提供可摘要的正文内容。"

    sentences = [
        item.strip()
        for item in re.split(r"[。！？!?；;\n\r]+", cleaned)
        if item.strip()
    ]
    summary = "。".join(sentences[:2]) if sentences else cleaned
    if len(summary) > max_chars:
        summary = summary[: max_chars - 3].rstrip() + "..."
    return summary
