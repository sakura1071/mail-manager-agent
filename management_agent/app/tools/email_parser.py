"""Rule-based mail/message parser for action item extraction."""

from __future__ import annotations

import re
from datetime import date, timedelta
from email.utils import parsedate_to_datetime
from typing import Any, Dict, Iterable, List, Optional

from ..models import Message, TodoItem, stable_hash
from ..priority import PriorityScorer, sort_todos


ACTION_PATTERNS = [
    r"\btodo\b",
    r"\baction required\b",
    r"\bplease\b",
    r"\bneed(?:s)? to\b",
    r"\bfollow up\b",
    r"\bsubmit\b",
    r"\breview\b",
    "待办",
    "请",
    "需要",
    "麻烦",
    "安排",
    "确认",
    "提交",
    "完成",
    "跟进",
    "处理",
    "评审",
]

NEGATIVE_PATTERNS = [
    "无需处理",
    "无需跟进",
    "不需要处理",
    "不需要跟进",
    "仅供参考",
    "no action required",
    "for your information",
    "fyi",
]

SUBJECT_ACTION_PATTERNS = [
    r"\btodo\b",
    r"\baction required\b",
    "待办",
    "请",
    "需要",
    "紧急",
]


class EmailParserTool:
    name = "email_parser"

    def run(
        self,
        messages: Iterable[Dict[str, Any] | Message],
        preferences: Optional[Dict[str, Any]] = None,
        reference_date: Optional[date] = None,
    ) -> List[TodoItem]:
        preferences = preferences or {}
        reference_date = reference_date or date.today()
        scorer = PriorityScorer(preferences)
        owner = str(preferences.get("default_owner") or "me")

        todos: List[TodoItem] = []
        seen_todo_ids = set()

        for raw_message in messages:
            message = self._coerce_message(raw_message)
            message_reference_date = self._message_reference_date(message, reference_date)
            for candidate in self._candidate_sentences(message):
                if not self._looks_actionable(candidate):
                    continue

                due_date = self._extract_due_date(candidate, message_reference_date)
                priority, reason = scorer.score(candidate, due_date, message_reference_date)
                title = self._clean_title(candidate)
                todo_id = stable_hash([message.message_id, title, candidate], length=20)
                if todo_id in seen_todo_ids:
                    continue
                seen_todo_ids.add(todo_id)

                todos.append(
                    TodoItem(
                        todo_id=todo_id,
                        message_id=message.message_id,
                        title=title,
                        detail=f"{message.subject} | {candidate}".strip(" |"),
                        source=message.channel,
                        sender=message.sender,
                        priority=priority,
                        priority_reason=reason,
                        due_date=due_date,
                        owner=owner,
                        raw_text=candidate,
                    )
                )

        return sort_todos(todos)

    @staticmethod
    def _coerce_message(raw_message: Dict[str, Any] | Message) -> Message:
        if isinstance(raw_message, Message):
            return raw_message
        return Message.from_mapping(dict(raw_message or {}))

    def _candidate_sentences(self, message: Message) -> List[str]:
        content_parts = []
        if self._subject_looks_actionable(message.subject):
            content_parts.append(message.subject)
        if message.body:
            content_parts.append(message.body)
        parts = re.split(r"[\n\r。！？!?；;]+", "\n".join(content_parts))
        return [part.strip(" -\t") for part in parts if part.strip(" -\t")]

    @staticmethod
    def _looks_actionable(text: str) -> bool:
        normalized = text.lower()
        if any(pattern in normalized for pattern in NEGATIVE_PATTERNS):
            return False
        return any(re.search(pattern, normalized) for pattern in ACTION_PATTERNS)

    @staticmethod
    def _subject_looks_actionable(text: str) -> bool:
        normalized = (text or "").lower()
        if any(pattern in normalized for pattern in NEGATIVE_PATTERNS):
            return False
        return any(re.search(pattern, normalized) for pattern in SUBJECT_ACTION_PATTERNS)

    @staticmethod
    def _clean_title(text: str) -> str:
        title = re.sub(
            r"^(todo|待办|action required|please|请|麻烦)[:：\-\s]*",
            "",
            text.strip(),
            flags=re.IGNORECASE,
        )
        title = re.sub(r"\s+", " ", title).strip()
        if len(title) > 120:
            title = title[:117].rstrip() + "..."
        return title or "Untitled task"

    def _extract_due_date(self, text: str, reference_date: date) -> Optional[str]:
        normalized = text.lower()

        exact = re.search(r"\b(20\d{2})[-/](\d{1,2})[-/](\d{1,2})\b", text)
        if exact:
            year, month, day = map(int, exact.groups())
            return date(year, month, day).isoformat()

        month_day = re.search(r"\b(\d{1,2})[-/](\d{1,2})\b", text)
        if month_day:
            month, day = map(int, month_day.groups())
            return date(reference_date.year, month, day).isoformat()

        if any(keyword in normalized for keyword in ["今天", "今日", "eod", "today"]):
            return reference_date.isoformat()

        if any(keyword in normalized for keyword in ["明天", "tomorrow"]):
            return (reference_date + timedelta(days=1)).isoformat()

        weekday_due = self._extract_weekday_due(normalized, reference_date)
        if weekday_due:
            return weekday_due.isoformat()

        return None

    @staticmethod
    def _extract_weekday_due(text: str, reference_date: date) -> Optional[date]:
        chinese_weekdays = {
            "一": 0,
            "二": 1,
            "三": 2,
            "四": 3,
            "五": 4,
            "六": 5,
            "日": 6,
            "天": 6,
        }
        match = re.search(r"(本周|这周|周|星期)([一二三四五六日天])", text)
        if match:
            target = chinese_weekdays[match.group(2)]
            delta = target - reference_date.weekday()
            if delta < 0:
                delta += 7
            return reference_date + timedelta(days=delta)

        english_weekdays = {
            "monday": 0,
            "tuesday": 1,
            "wednesday": 2,
            "thursday": 3,
            "friday": 4,
            "saturday": 5,
            "sunday": 6,
        }
        for word, target in english_weekdays.items():
            if word in text:
                delta = target - reference_date.weekday()
                if delta < 0:
                    delta += 7
                return reference_date + timedelta(days=delta)

        return None

    @staticmethod
    def _message_reference_date(message: Message, fallback: date) -> date:
        if not message.received_at:
            return fallback
        value = str(message.received_at)
        try:
            return date.fromisoformat(value[:10])
        except ValueError:
            pass
        try:
            return parsedate_to_datetime(value).date()
        except (TypeError, ValueError, IndexError, AttributeError):
            return fallback
