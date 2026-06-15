"""LLM-powered extraction, classification, and summarization helpers."""

from __future__ import annotations

import json
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from ..llm_client import LLMClient
from ..models import MailDigestReport, Message, TodoItem, stable_hash
from ..priority import PriorityScorer, sort_todos
from ..text_cleaning import sanitize_visible_text
from .mail_reporter import CATEGORY_LABELS, MailReportTool


VALID_PRIORITIES = {"high", "medium", "low"}
VALID_CATEGORIES = set(CATEGORY_LABELS)
DEFAULT_MAIL_REPORT_CHUNK_SIZE = 6
DEFAULT_MAIL_REPORT_BODY_CHARS = 1200
DEFAULT_MAIL_REPORT_MAX_TOKENS = 2600


class LLMTodoExtractor:
    def __init__(self, client: LLMClient) -> None:
        self.client = client

    def run(
        self,
        messages: Iterable[Message],
        preferences: Optional[Dict[str, Any]] = None,
        reference_date: Optional[date] = None,
    ) -> List[TodoItem]:
        if not self.client or not self.client.is_configured:
            raise RuntimeError("LLM todo extractor is not configured")
        preferences = preferences or {}
        reference_date = reference_date or date.today()
        owner = str(preferences.get("default_owner") or "me")
        payload = [_message_payload(message) for message in messages]
        if not payload:
            return []

        response = self.client.chat_json(
            [
                {
                    "role": "system",
                    "content": (
                        "You are the core reasoning engine for an office automation agent. "
                        "Extract only concrete actionable todos from emails/messages. "
                        "Judge intent from the whole message, not from keyword matching. "
                        "Return strict JSON only. No markdown."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        "Extract todos from the messages below. "
                        "Use priority high/medium/low. due_date must be YYYY-MM-DD or null. "
                        f"Reference date: {reference_date.isoformat()}. "
                        "JSON schema: {\"todos\":[{\"message_id\":\"...\",\"title\":\"...\","
                        "\"detail\":\"...\",\"priority\":\"high|medium|low\","
                        "\"priority_reason\":\"...\",\"due_date\":null,\"raw_text\":\"...\"}]}.\n"
                        "Messages: "
                        + json.dumps(payload, ensure_ascii=False)
                    ),
                },
            ],
            temperature=0.0,
            max_tokens=2500,
        )
        raw_todos = response.get("todos", response) if isinstance(response, dict) else response
        if not isinstance(raw_todos, list):
            raise RuntimeError("LLM todo response is not a list")

        by_id = {item["message_id"]: item for item in payload}
        scorer = PriorityScorer(preferences)
        todos: List[TodoItem] = []
        seen = set()
        for item in raw_todos:
            if not isinstance(item, dict):
                continue
            message_id = str(item.get("message_id") or "")
            title = _clean_text(str(item.get("title") or ""))
            if not message_id or not title:
                continue
            source_message = by_id.get(message_id, {})
            due_date = item.get("due_date") or None
            priority = str(item.get("priority") or "").lower()
            if priority not in VALID_PRIORITIES:
                priority, reason = scorer.score(title, due_date, reference_date)
            else:
                reason = str(item.get("priority_reason") or "llm priority")
            detail = _clean_text(str(item.get("detail") or title))
            raw_text = _clean_text(str(item.get("raw_text") or detail))
            todo_id = stable_hash([message_id, title, detail], length=20)
            if todo_id in seen:
                continue
            seen.add(todo_id)
            todos.append(
                TodoItem(
                    todo_id=todo_id,
                    message_id=message_id,
                    title=title[:120],
                    detail=detail,
                    source=str(source_message.get("channel") or "email"),
                    sender=str(source_message.get("sender") or ""),
                    priority=priority,
                    priority_reason=reason,
                    due_date=due_date,
                    owner=owner,
                    raw_text=raw_text,
                )
            )
        return sort_todos(todos)


class LLMMailReportTool:
    def __init__(
        self,
        client: LLMClient,
        default_output_dir: Optional[str | Path] = None,
    ) -> None:
        self.client = client
        self.exporter = MailReportTool(default_output_dir)

    def run(
        self,
        messages: Iterable[Message],
        date_from: str,
        date_to: str,
        export_formats: Optional[List[str]] = None,
        output_dir: Optional[str | Path] = None,
    ) -> MailDigestReport:
        if not self.client or not self.client.is_configured:
            raise RuntimeError("LLM mail reporter is not configured")
        messages = list(messages)
        if not messages:
            report = MailDigestReport(
                date_from=date_from,
                date_to=date_to,
                total_messages=0,
                valuable_messages=0,
                category_counts={category: 0 for category in CATEGORY_LABELS},
                overview=f"{date_from} 至 {date_to} 未读取到邮件。",
                classifications=[],
                valuable_summaries=[],
                export_paths={},
            )
            report.export_paths = self.exporter.export(
                report,
                export_formats or ["txt"],
                output_dir,
            )
            return report

        records = self._summarize_messages(messages, date_from, date_to)
        category_counts = dict(Counter(item["category"] for item in records))
        for category in CATEGORY_LABELS:
            category_counts.setdefault(category, 0)
        valuable = [item for item in records if item.get("is_valuable")]
        overview = self._overview(date_from, date_to, len(messages), category_counts, valuable)
        report = MailDigestReport(
            date_from=date_from,
            date_to=date_to,
            total_messages=len(messages),
            valuable_messages=len(valuable),
            category_counts=category_counts,
            overview=overview,
            classifications=[
                {
                    "message_id": item["message_id"],
                    "category": item["category"],
                    "category_label": item["category_label"],
                    "confidence": item.get("confidence", 0.75),
                    "value_score": item.get("value_score", 0),
                    "is_valuable": item.get("is_valuable", False),
                    "reasons": item.get("reasons", ["llm classified"]),
                }
                for item in records
            ],
            valuable_summaries=[
                {
                    "message_id": item["message_id"],
                    "subject": item.get("subject", ""),
                    "sender": item.get("sender", ""),
                    "received_at": item.get("received_at"),
                    "category": item["category"],
                    "category_label": item["category_label"],
                    "is_valuable": True,
                    "summary": item.get("summary", ""),
                    "value_score": item.get("value_score", 0),
                }
                for item in valuable
            ],
            export_paths={},
        )
        report.export_paths = self.exporter.export(report, export_formats or ["txt"], output_dir)
        return report

    def _summarize_messages(
        self,
        messages: List[Message],
        date_from: str,
        date_to: str,
    ) -> List[Dict[str, Any]]:
        all_records: List[Dict[str, Any]] = []
        for chunk in _chunks(messages, DEFAULT_MAIL_REPORT_CHUNK_SIZE):
            payload = [
                _message_payload(message, max_body_chars=DEFAULT_MAIL_REPORT_BODY_CHARS)
                for message in chunk
            ]
            response = self.client.chat_json(
                [
                    {
                        "role": "system",
                        "content": (
                            "You are the core LLM analyst for an office email agent. "
                            "Classify and summarize by understanding the whole email: sender, "
                            "subject, body, business intent, and likely user value. "
                            "Do not use simple keyword matching. A term such as account risk, "
                            "store ban, login, or security can appear in a sales pitch; if the "
                            "primary intent is promotion, classify it as spam. Real security "
                            "mail should look like an account-protection notice from a relevant "
                            "service, not a marketing hook. Return strict JSON only. No markdown."
                        ),
                    },
                    {
                        "role": "user",
                        "content": (
                            "Classify each email into one of: work, job, spam, security, "
                            "finance, notification, personal, other. "
                            "For each valuable email, write one concise Chinese one-sentence summary. "
                            "For low-value or spam email, is_valuable should normally be false. "
                            f"Date range: {date_from} to {date_to}. "
                            "JSON schema: {\"emails\":[{\"message_id\":\"...\",\"category\":\"work\","
                            "\"confidence\":0.8,\"value_score\":3,\"is_valuable\":true,"
                            "\"summary\":\"...\",\"reasons\":[\"...\"]}]}.\n"
                            "Emails: "
                            + json.dumps(payload, ensure_ascii=False)
                        ),
                    },
                ],
                temperature=0.0,
                max_tokens=DEFAULT_MAIL_REPORT_MAX_TOKENS,
            )
            records = response.get("emails", response) if isinstance(response, dict) else response
            if not isinstance(records, list):
                raise RuntimeError("LLM mail report response is not a list")
            message_lookup = {message.message_id: message for message in chunk}
            seen_ids = set()
            for record in records:
                normalized = self._normalize_record(record, message_lookup)
                if normalized:
                    seen_ids.add(normalized["message_id"])
                    all_records.append(normalized)
            for message in chunk:
                if message.message_id not in seen_ids:
                    all_records.append(self._missing_record(message))
        return all_records

    def _normalize_record(
        self,
        record: Any,
        message_lookup: Dict[str, Message],
    ) -> Optional[Dict[str, Any]]:
        if not isinstance(record, dict):
            return None
        message_id = str(record.get("message_id") or "")
        message = message_lookup.get(message_id)
        if not message:
            return None

        category = str(record.get("category") or "other").lower()
        if category not in VALID_CATEGORIES:
            category = "other"

        value_score = _clamp_int(_safe_int(record.get("value_score"), default=0), -5, 5)
        is_valuable = _safe_bool(
            record.get("is_valuable"),
            default=(value_score >= 2 and category != "spam"),
        )
        summary = _clean_text(str(record.get("summary") or message.subject or "No summary."))
        reasons = record.get("reasons") if isinstance(record.get("reasons"), list) else []
        clean_reasons = [_clean_text(str(reason)) for reason in reasons if str(reason).strip()]
        if not clean_reasons:
            clean_reasons = ["llm classified"]

        return {
            "message_id": message_id,
            "subject": message.subject,
            "sender": message.sender,
            "received_at": message.received_at,
            "category": category,
            "category_label": CATEGORY_LABELS[category],
            "confidence": _clamp_float(
                _safe_float(record.get("confidence"), default=0.75),
                0.0,
                1.0,
            ),
            "value_score": value_score,
            "is_valuable": is_valuable,
            "summary": summary,
            "reasons": clean_reasons,
        }

    @staticmethod
    def _missing_record(message: Message) -> Dict[str, Any]:
        summary = _clean_text(message.subject or message.body or "No summary.")
        return {
            "message_id": message.message_id,
            "subject": message.subject,
            "sender": message.sender,
            "received_at": message.received_at,
            "category": "other",
            "category_label": CATEGORY_LABELS["other"],
            "confidence": 0.0,
            "value_score": 0,
            "is_valuable": False,
            "summary": summary,
            "reasons": ["llm omitted this message"],
        }

    @staticmethod
    def _overview(
        date_from: str,
        date_to: str,
        total: int,
        category_counts: Dict[str, int],
        valuable: List[Dict[str, Any]],
    ) -> str:
        top_categories = [
            f"{CATEGORY_LABELS.get(category, category)} {count} 封"
            for category, count in sorted(
                category_counts.items(),
                key=lambda item: item[1],
                reverse=True,
            )
            if count
        ][:4]
        key_subjects = [item.get("subject") or item.get("summary", "")[:30] for item in valuable[:5]]
        overview = (
            f"{date_from} 至 {date_to} 共读取 {total} 封邮件，"
            f"其中 {len(valuable)} 封由 LLM 判断为有价值邮件。"
        )
        if top_categories:
            overview += "主要类别：" + "、".join(top_categories) + "。"
        if key_subjects:
            overview += "重点关注：" + "；".join(key_subjects) + "。"
        return overview


def _message_payload(message: Message, max_body_chars: int = 1200) -> Dict[str, Any]:
    body = _clean_text(message.body)[:max_body_chars]
    return {
        "message_id": message.message_id,
        "sender": message.sender,
        "subject": message.subject,
        "received_at": message.received_at,
        "channel": message.channel,
        "body": body,
    }


def _clean_text(value: str) -> str:
    return sanitize_visible_text(value or "").strip()


def _chunks(items: List[Message], size: int) -> Iterable[List[Message]]:
    for index in range(0, len(items), size):
        yield items[index : index + size]


def _safe_bool(value: Any, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    if text in {"true", "1", "yes", "y"}:
        return True
    if text in {"false", "0", "no", "n"}:
        return False
    return default


def _safe_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _safe_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _clamp_int(value: int, minimum: int, maximum: int) -> int:
    return max(minimum, min(maximum, value))


def _clamp_float(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, value))
