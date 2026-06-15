"""JSON-backed memory for processed messages and user preferences."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional


BASE_DIR = Path(__file__).resolve().parents[1]
DEFAULT_MEMORY_PATH = BASE_DIR / "data" / "memory.json"

DEFAULT_PREFERENCES: Dict[str, Any] = {
    "default_owner": "me",
    "ignored_senders": [],
    "task_output_path": str(BASE_DIR / "data" / "tasks.jsonl"),
    "summary_output_dir": str(BASE_DIR / "data" / "summaries"),
    "summary_language": "zh",
    "priority_keywords": {
        "high": [],
        "medium": [],
        "low": [],
    },
}


def _initial_memory() -> Dict[str, Any]:
    return {
        "processed_message_ids": [],
        "preferences": deepcopy(DEFAULT_PREFERENCES),
        "task_history": [],
        "daily_summaries": [],
    }


class MemoryStore:
    def __init__(self, path: Optional[str | Path] = None) -> None:
        self.path = Path(path or DEFAULT_MEMORY_PATH)

    def load(self) -> Dict[str, Any]:
        if not self.path.exists():
            return _initial_memory()

        with self.path.open("r", encoding="utf-8") as file:
            data = json.load(file)

        memory = _initial_memory()
        memory.update(data)
        memory["preferences"] = self._merge_preferences(data.get("preferences") or {})
        memory["processed_message_ids"] = list(
            dict.fromkeys(memory.get("processed_message_ids") or [])
        )
        memory["task_history"] = list(memory.get("task_history") or [])
        memory["daily_summaries"] = list(memory.get("daily_summaries") or [])
        return memory

    def save(self, data: Dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self.path.with_suffix(self.path.suffix + ".tmp")
        with tmp_path.open("w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)
        tmp_path.replace(self.path)

    def get_preferences(self) -> Dict[str, Any]:
        return dict(self.load()["preferences"])

    def update_preferences(self, patch: Dict[str, Any]) -> Dict[str, Any]:
        memory = self.load()
        memory["preferences"] = self._merge_preferences(patch, memory["preferences"])
        self.save(memory)
        return dict(memory["preferences"])

    def has_processed(self, message_id: str) -> bool:
        return message_id in set(self.load().get("processed_message_ids") or [])

    def mark_messages_processed(self, message_ids: Iterable[str]) -> None:
        memory = self.load()
        existing = list(memory.get("processed_message_ids") or [])
        merged = list(dict.fromkeys(existing + [mid for mid in message_ids if mid]))
        memory["processed_message_ids"] = merged
        self.save(memory)

    def add_task_history(self, tasks: List[Dict[str, Any]]) -> None:
        if not tasks:
            return
        memory = self.load()
        memory["task_history"] = list(memory.get("task_history") or []) + tasks
        self.save(memory)

    def add_summary(self, summary: Dict[str, Any]) -> None:
        memory = self.load()
        memory["daily_summaries"] = list(memory.get("daily_summaries") or []) + [summary]
        self.save(memory)

    def latest_summary(self) -> Optional[Dict[str, Any]]:
        summaries = self.load().get("daily_summaries") or []
        if not summaries:
            return None
        return summaries[-1]

    def clear(
        self,
        clear_processed: bool = True,
        clear_task_history: bool = True,
        clear_summaries: bool = True,
        reset_preferences: bool = False,
    ) -> Dict[str, Any]:
        memory = self.load()
        before = {
            "processed_message_ids": len(memory.get("processed_message_ids") or []),
            "task_history": len(memory.get("task_history") or []),
            "daily_summaries": len(memory.get("daily_summaries") or []),
            "preferences_reset": reset_preferences,
        }

        if clear_processed:
            memory["processed_message_ids"] = []
        if clear_task_history:
            memory["task_history"] = []
        if clear_summaries:
            memory["daily_summaries"] = []
        if reset_preferences:
            memory["preferences"] = deepcopy(DEFAULT_PREFERENCES)

        self.save(memory)
        after = {
            "processed_message_ids": len(memory.get("processed_message_ids") or []),
            "task_history": len(memory.get("task_history") or []),
            "daily_summaries": len(memory.get("daily_summaries") or []),
        }
        return {
            "memory_path": str(self.path),
            "cleared": {
                "processed_message_ids": clear_processed,
                "task_history": clear_task_history,
                "daily_summaries": clear_summaries,
                "preferences": reset_preferences,
            },
            "before": before,
            "after": after,
            "preferences": memory.get("preferences") or {},
        }

    @staticmethod
    def _merge_preferences(
        patch: Dict[str, Any],
        base: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        merged = deepcopy(DEFAULT_PREFERENCES)
        if base:
            merged.update(base)
        for key, value in (patch or {}).items():
            if key == "priority_keywords":
                priority = dict(merged.get("priority_keywords") or {})
                for level in ("high", "medium", "low"):
                    if level in (value or {}):
                        priority[level] = list(value[level] or [])
                merged[key] = priority
            else:
                merged[key] = value
        return merged
