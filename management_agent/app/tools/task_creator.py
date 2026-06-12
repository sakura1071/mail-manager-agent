"""Task creation tool with file and optional HTTP API sinks."""

from __future__ import annotations

import json
import urllib.request
from pathlib import Path
from typing import Iterable, List, Optional

from ..memory import DEFAULT_PREFERENCES
from ..models import TaskRecord, TodoItem, stable_hash, utc_now_iso


class TaskCreatorTool:
    name = "task_creator"

    def __init__(self, default_output_path: Optional[str | Path] = None) -> None:
        self.default_output_path = Path(
            default_output_path or DEFAULT_PREFERENCES["task_output_path"]
        )

    def run(
        self,
        todos: Iterable[TodoItem],
        output_mode: str = "file",
        api_endpoint: Optional[str] = None,
        output_path: Optional[str | Path] = None,
    ) -> List[TaskRecord]:
        tasks = [self._to_task(todo, output_mode) for todo in todos]
        if not tasks:
            return []

        if output_mode == "file":
            self._write_jsonl(tasks, Path(output_path or self.default_output_path))
        elif output_mode == "api":
            self._post_tasks(tasks, api_endpoint)
        else:
            raise ValueError("output_mode must be 'file' or 'api'")

        return tasks

    @staticmethod
    def _to_task(todo: TodoItem, sink: str) -> TaskRecord:
        task_id = stable_hash([todo.todo_id, todo.title, todo.due_date or ""], length=20)
        return TaskRecord(
            task_id=task_id,
            todo_id=todo.todo_id,
            source_message_id=todo.message_id,
            title=todo.title,
            detail=todo.detail,
            priority=todo.priority,
            due_date=todo.due_date,
            owner=todo.owner,
            status="open",
            created_at=utc_now_iso(),
            sink=sink,
        )

    @staticmethod
    def _write_jsonl(tasks: List[TaskRecord], output_path: Path) -> None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with output_path.open("a", encoding="utf-8") as file:
            for task in tasks:
                file.write(json.dumps(task.to_dict(), ensure_ascii=False) + "\n")

    @staticmethod
    def _post_tasks(tasks: List[TaskRecord], api_endpoint: Optional[str]) -> None:
        if not api_endpoint:
            raise ValueError("api_endpoint is required when output_mode='api'")

        for task in tasks:
            payload = json.dumps(task.to_dict(), ensure_ascii=False).encode("utf-8")
            request = urllib.request.Request(
                api_endpoint,
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(request, timeout=10) as response:
                if response.status >= 400:
                    raise RuntimeError(f"task API returned HTTP {response.status}")

