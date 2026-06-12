"""LangGraph workflow for the office automation agent."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, TypedDict

from .memory import DEFAULT_MEMORY_PATH, MemoryStore
from .models import AgentResult, DailySummary, Message, TaskRecord, TodoItem
from .tools.email_parser import EmailParserTool
from .tools.summarizer import SummaryGeneratorTool
from .tools.task_creator import TaskCreatorTool

try:
    from langgraph.graph import END, StateGraph

    LANGGRAPH_AVAILABLE = True
except ImportError:
    END = "__end__"
    StateGraph = None
    LANGGRAPH_AVAILABLE = False


BASE_DIR = Path(__file__).resolve().parents[1]
SAMPLE_MESSAGES_PATH = BASE_DIR / "data" / "sample_messages.json"


class WorkflowState(TypedDict, total=False):
    messages: List[Any]
    all_messages: List[Message]
    new_messages: List[Message]
    todos: List[TodoItem]
    tasks: List[TaskRecord]
    summary: DailySummary
    preferences: Dict[str, Any]
    preferences_update: Dict[str, Any]
    output_mode: str
    api_endpoint: Optional[str]
    task_output_path: Optional[str]
    summary_output_dir: Optional[str]
    reference_date: Optional[str]
    errors: List[str]


class SequentialWorkflow:
    """Small local fallback used only when langgraph is not installed."""

    def __init__(self, nodes: List[Callable[[WorkflowState], Dict[str, Any]]]) -> None:
        self.nodes = nodes

    def invoke(self, state: WorkflowState) -> WorkflowState:
        current: WorkflowState = dict(state)
        for node in self.nodes:
            update = node(current)
            if update:
                current.update(update)
        return current


def build_management_graph(
    memory_path: Optional[str | Path] = None,
    task_output_path: Optional[str | Path] = None,
    summary_output_dir: Optional[str | Path] = None,
):
    memory = MemoryStore(memory_path or DEFAULT_MEMORY_PATH)
    parser = EmailParserTool()
    task_creator = TaskCreatorTool(task_output_path)
    summarizer = SummaryGeneratorTool(summary_output_dir)

    def load_memory(state: WorkflowState) -> Dict[str, Any]:
        preferences_update = state.get("preferences_update") or {}
        if preferences_update:
            preferences = memory.update_preferences(preferences_update)
        else:
            preferences = memory.get_preferences()
        return {"preferences": preferences, "errors": list(state.get("errors") or [])}

    def filter_messages(state: WorkflowState) -> Dict[str, Any]:
        memory_data = memory.load()
        processed = set(memory_data.get("processed_message_ids") or [])
        preferences = state.get("preferences") or {}
        ignored_senders = {
            str(sender).lower() for sender in preferences.get("ignored_senders", [])
        }

        all_messages = [
            raw if isinstance(raw, Message) else Message.from_mapping(raw)
            for raw in state.get("messages", [])
        ]
        new_messages = [
            message
            for message in all_messages
            if message.message_id not in processed
            and message.sender.lower() not in ignored_senders
        ]
        return {"all_messages": all_messages, "new_messages": new_messages}

    def parse_messages(state: WorkflowState) -> Dict[str, Any]:
        reference_date = _parse_reference_date(state.get("reference_date"))
        todos = parser.run(
            state.get("new_messages", []),
            preferences=state.get("preferences") or {},
            reference_date=reference_date,
        )
        return {"todos": todos}

    def create_tasks(state: WorkflowState) -> Dict[str, Any]:
        preferences = state.get("preferences") or {}
        output_path = (
            state.get("task_output_path")
            or preferences.get("task_output_path")
            or str(BASE_DIR / "data" / "tasks.jsonl")
        )
        tasks = task_creator.run(
            state.get("todos", []),
            output_mode=state.get("output_mode") or "file",
            api_endpoint=state.get("api_endpoint"),
            output_path=output_path,
        )
        return {"tasks": tasks}

    def summarize(state: WorkflowState) -> Dict[str, Any]:
        preferences = state.get("preferences") or {}
        output_dir = (
            state.get("summary_output_dir")
            or preferences.get("summary_output_dir")
            or str(BASE_DIR / "data" / "summaries")
        )
        summary = summarizer.run(
            all_messages=state.get("all_messages", []),
            new_messages=state.get("new_messages", []),
            todos=state.get("todos", []),
            tasks=state.get("tasks", []),
            preferences=preferences,
            reference_date=_parse_reference_date(state.get("reference_date")),
            output_dir=output_dir,
        )
        return {"summary": summary}

    def persist_memory(state: WorkflowState) -> Dict[str, Any]:
        new_message_ids = [message.message_id for message in state.get("new_messages", [])]
        memory.mark_messages_processed(new_message_ids)
        memory.add_task_history([task.to_dict() for task in state.get("tasks", [])])
        summary = state.get("summary")
        if summary:
            memory.add_summary(summary.to_dict())
        return {}

    nodes = [
        load_memory,
        filter_messages,
        parse_messages,
        create_tasks,
        summarize,
        persist_memory,
    ]

    if not LANGGRAPH_AVAILABLE:
        return SequentialWorkflow(nodes)

    graph = StateGraph(WorkflowState)
    graph.add_node("load_memory", load_memory)
    graph.add_node("filter_messages", filter_messages)
    graph.add_node("parse_messages", parse_messages)
    graph.add_node("create_tasks", create_tasks)
    graph.add_node("summarize", summarize)
    graph.add_node("persist_memory", persist_memory)

    graph.set_entry_point("load_memory")
    graph.add_edge("load_memory", "filter_messages")
    graph.add_edge("filter_messages", "parse_messages")
    graph.add_edge("parse_messages", "create_tasks")
    graph.add_edge("create_tasks", "summarize")
    graph.add_edge("summarize", "persist_memory")
    graph.add_edge("persist_memory", END)
    return graph.compile()


def run_management_agent(
    messages: List[Dict[str, Any]],
    memory_path: Optional[str | Path] = None,
    task_output_path: Optional[str | Path] = None,
    summary_output_dir: Optional[str | Path] = None,
    output_mode: str = "file",
    api_endpoint: Optional[str] = None,
    preferences_update: Optional[Dict[str, Any]] = None,
    reference_date: Optional[str] = None,
) -> Dict[str, Any]:
    workflow = build_management_graph(
        memory_path=memory_path,
        task_output_path=task_output_path,
        summary_output_dir=summary_output_dir,
    )
    final_state = workflow.invoke(
        {
            "messages": messages,
            "output_mode": output_mode,
            "api_endpoint": api_endpoint,
            "preferences_update": preferences_update or {},
            "task_output_path": str(task_output_path) if task_output_path else None,
            "summary_output_dir": str(summary_output_dir) if summary_output_dir else None,
            "reference_date": reference_date,
            "errors": [],
        }
    )
    return _state_to_result(final_state).to_dict()


def load_sample_messages(path: Optional[str | Path] = None) -> List[Dict[str, Any]]:
    target = Path(path or SAMPLE_MESSAGES_PATH)
    with target.open("r", encoding="utf-8") as file:
        return json.load(file)


def _state_to_result(state: WorkflowState) -> AgentResult:
    summary = state.get("summary")
    return AgentResult(
        messages_seen=len(state.get("all_messages", [])),
        new_messages=len(state.get("new_messages", [])),
        todos=[todo.to_dict() for todo in state.get("todos", [])],
        tasks=[task.to_dict() for task in state.get("tasks", [])],
        summary=summary.to_dict() if summary else {},
        errors=list(state.get("errors") or []),
    )


def _parse_reference_date(value: Optional[str]) -> date:
    if not value:
        return date.today()
    return date.fromisoformat(str(value))


if __name__ == "__main__":
    result = run_management_agent(load_sample_messages())
    print(json.dumps(result, ensure_ascii=False, indent=2))

