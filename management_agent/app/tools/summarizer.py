"""Daily work summary generator."""

from __future__ import annotations

from collections import Counter
from datetime import date
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from ..memory import DEFAULT_PREFERENCES
from ..models import DailySummary, Message, TaskRecord, TodoItem


class SummaryGeneratorTool:
    name = "summary_generator"

    def __init__(self, default_output_dir: Optional[str | Path] = None) -> None:
        self.default_output_dir = Path(
            default_output_dir or DEFAULT_PREFERENCES["summary_output_dir"]
        )

    def run(
        self,
        all_messages: Iterable[Message],
        new_messages: Iterable[Message],
        todos: Iterable[TodoItem],
        tasks: Iterable[TaskRecord],
        preferences: Optional[Dict] = None,
        reference_date: Optional[date] = None,
        output_dir: Optional[str | Path] = None,
    ) -> DailySummary:
        preferences = preferences or {}
        reference_date = reference_date or date.today()
        all_messages = list(all_messages)
        new_messages = list(new_messages)
        todos = list(todos)
        tasks = list(tasks)
        priority_counts = dict(Counter(task.priority for task in tasks))
        for level in ("high", "medium", "low"):
            priority_counts.setdefault(level, 0)

        highlights = [task.title for task in tasks[:5]]
        risks = [
            task.title
            for task in tasks
            if task.priority == "high" or task.due_date == reference_date.isoformat()
        ][:5]
        next_actions = [
            f"{task.title} ({task.priority})" for task in tasks[:5]
        ] or ["暂无新增任务"]

        summary = DailySummary(
            date=reference_date.isoformat(),
            total_messages=len(all_messages),
            new_messages=len(new_messages),
            total_todos=len(todos),
            created_tasks=len(tasks),
            priority_counts=priority_counts,
            highlights=highlights or ["暂无新增重点事项"],
            risks=risks or ["暂无高优先级或当天截止风险"],
            next_actions=next_actions,
        )
        summary.markdown = self._to_markdown(summary, preferences)
        summary.summary_path = str(self._write_markdown(summary, output_dir))
        return summary

    def _write_markdown(
        self,
        summary: DailySummary,
        output_dir: Optional[str | Path] = None,
    ) -> Path:
        target_dir = Path(output_dir or self.default_output_dir)
        target_dir.mkdir(parents=True, exist_ok=True)
        path = target_dir / f"daily_summary_{summary.date}.md"
        path.write_text(summary.markdown, encoding="utf-8")
        return path

    @staticmethod
    def _to_markdown(summary: DailySummary, preferences: Dict) -> str:
        language = preferences.get("summary_language", "zh")
        if language == "en":
            return "\n".join(
                [
                    f"# Daily Work Summary - {summary.date}",
                    "",
                    f"- Messages seen: {summary.total_messages}",
                    f"- New messages: {summary.new_messages}",
                    f"- Todos extracted: {summary.total_todos}",
                    f"- Tasks created: {summary.created_tasks}",
                    f"- Priority counts: {summary.priority_counts}",
                    "",
                    "## Highlights",
                    *[f"- {item}" for item in summary.highlights],
                    "",
                    "## Risks",
                    *[f"- {item}" for item in summary.risks],
                    "",
                    "## Next Actions",
                    *[f"- {item}" for item in summary.next_actions],
                    "",
                ]
            )

        return "\n".join(
            [
                f"# 每日工作摘要 - {summary.date}",
                "",
                f"- 处理消息总数：{summary.total_messages}",
                f"- 新增消息数：{summary.new_messages}",
                f"- 提取待办数：{summary.total_todos}",
                f"- 创建任务数：{summary.created_tasks}",
                f"- 优先级统计：{summary.priority_counts}",
                "",
                "## 重点事项",
                *[f"- {item}" for item in summary.highlights],
                "",
                "## 风险提示",
                *[f"- {item}" for item in summary.risks],
                "",
                "## 下一步行动",
                *[f"- {item}" for item in summary.next_actions],
                "",
            ]
        )

