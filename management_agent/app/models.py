"""Core dataclasses shared by the workflow, tools, and API layer."""

from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


Priority = str


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def stable_hash(parts: List[str], length: int = 16) -> str:
    payload = "\n".join(part or "" for part in parts)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:length]


def stable_message_id(data: Dict[str, Any]) -> str:
    return stable_hash(
        [
            str(data.get("sender", "")),
            str(data.get("subject", "")),
            str(data.get("body", "")),
            str(data.get("received_at", "")),
            str(data.get("channel", "")),
        ]
    )


@dataclass
class Message:
    message_id: str
    sender: str = ""
    subject: str = ""
    body: str = ""
    received_at: Optional[str] = None
    channel: str = "email"
    metadata: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_mapping(cls, data: Dict[str, Any]) -> "Message":
        payload = dict(data or {})
        message_id = str(payload.get("message_id") or "").strip()
        if not message_id:
            message_id = stable_message_id(payload)
        return cls(
            message_id=message_id,
            sender=str(payload.get("sender") or ""),
            subject=str(payload.get("subject") or ""),
            body=str(payload.get("body") or ""),
            received_at=payload.get("received_at"),
            channel=str(payload.get("channel") or "email"),
            metadata=dict(payload.get("metadata") or {}),
        )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class TodoItem:
    todo_id: str
    message_id: str
    title: str
    detail: str
    source: str
    sender: str
    priority: Priority
    priority_reason: str
    due_date: Optional[str] = None
    owner: str = "me"
    raw_text: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class TaskRecord:
    task_id: str
    todo_id: str
    source_message_id: str
    title: str
    detail: str
    priority: Priority
    due_date: Optional[str]
    owner: str
    status: str
    created_at: str
    sink: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class DailySummary:
    date: str
    total_messages: int
    new_messages: int
    total_todos: int
    created_tasks: int
    priority_counts: Dict[str, int]
    highlights: List[str]
    risks: List[str]
    next_actions: List[str]
    summary_path: Optional[str] = None
    markdown: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class MailClassification:
    message_id: str
    category: str
    category_label: str
    confidence: float
    value_score: int
    is_valuable: bool
    reasons: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class MailBriefSummary:
    message_id: str
    subject: str
    sender: str
    received_at: Optional[str]
    category: str
    category_label: str
    is_valuable: bool
    summary: str
    value_score: int

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class MailDigestReport:
    date_from: str
    date_to: str
    total_messages: int
    valuable_messages: int
    category_counts: Dict[str, int]
    overview: str
    classifications: List[Dict[str, Any]]
    valuable_summaries: List[Dict[str, Any]]
    export_paths: Dict[str, str]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class AgentResult:
    messages_seen: int
    new_messages: int
    todos: List[Dict[str, Any]]
    tasks: List[Dict[str, Any]]
    summary: Dict[str, Any]
    errors: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
