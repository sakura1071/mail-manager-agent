"""Priority scoring and task sorting helpers."""

from __future__ import annotations

from datetime import date
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .models import TodoItem


PRIORITY_RANK = {"high": 0, "medium": 1, "low": 2}

DEFAULT_KEYWORDS = {
    "high": [
        "紧急",
        "立即",
        "尽快",
        "今天",
        "今日",
        "下班前",
        "阻塞",
        "截止",
        "asap",
        "urgent",
        "today",
        "eod",
        "blocker",
        "p0",
        "p1",
    ],
    "medium": [
        "明天",
        "本周",
        "这周",
        "周五",
        "优先",
        "tomorrow",
        "this week",
        "priority",
        "p2",
    ],
    "low": [
        "有空",
        "不急",
        "稍后",
        "低优",
        "later",
        "when you have time",
        "low priority",
        "p3",
    ],
}


class PriorityScorer:
    def __init__(self, preferences: Optional[Dict[str, Any]] = None) -> None:
        preferences = preferences or {}
        custom = preferences.get("priority_keywords") or {}
        self.keywords = {
            level: list(DEFAULT_KEYWORDS.get(level, [])) + list(custom.get(level, []))
            for level in ("high", "medium", "low")
        }

    def score(
        self,
        text: str,
        due_date: Optional[str] = None,
        reference_date: Optional[date] = None,
    ) -> Tuple[str, str]:
        reference_date = reference_date or date.today()
        normalized = (text or "").lower()
        reasons: List[str] = []

        matched = self._matched_keywords(normalized, self.keywords["high"])
        if matched:
            reasons.append(f"matched high keywords: {', '.join(matched[:3])}")
            return "high", "; ".join(reasons)

        if due_date:
            try:
                due = date.fromisoformat(due_date)
                days_left = (due - reference_date).days
                if days_left <= 0:
                    return "high", "due today or overdue"
                if days_left <= 2:
                    reasons.append("due within two days")
            except ValueError:
                pass

        matched = self._matched_keywords(normalized, self.keywords["medium"])
        if matched:
            reasons.append(f"matched medium keywords: {', '.join(matched[:3])}")
            return "medium", "; ".join(reasons)

        if reasons:
            return "medium", "; ".join(reasons)

        matched = self._matched_keywords(normalized, self.keywords["low"])
        if matched:
            return "low", f"matched low keywords: {', '.join(matched[:3])}"

        return "medium", "default priority"

    @staticmethod
    def _matched_keywords(text: str, keywords: Iterable[str]) -> List[str]:
        return [keyword for keyword in keywords if keyword.lower() in text]


def sort_todos(todos: List[TodoItem]) -> List[TodoItem]:
    def sort_key(todo: TodoItem) -> Tuple[int, str, str]:
        due = todo.due_date or "9999-12-31"
        return (PRIORITY_RANK.get(todo.priority, 1), due, todo.title.lower())

    return sorted(todos, key=sort_key)

