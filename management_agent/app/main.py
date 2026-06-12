"""FastAPI deployment entry point."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .graph import LANGGRAPH_AVAILABLE, run_management_agent
from .memory import DEFAULT_MEMORY_PATH, MemoryStore

try:
    from fastapi import FastAPI, HTTPException
    from pydantic import BaseModel, Field
except ImportError as exc:  # pragma: no cover - exercised only without deps.
    FastAPI = None
    HTTPException = None
    BaseModel = object
    Field = None
    IMPORT_ERROR = exc
else:
    IMPORT_ERROR = None


if FastAPI is not None:

    class MessageIn(BaseModel):
        message_id: Optional[str] = None
        sender: str = ""
        subject: str = ""
        body: str = ""
        received_at: Optional[str] = None
        channel: str = "email"
        metadata: Dict[str, Any] = Field(default_factory=dict)

    class RunRequest(BaseModel):
        messages: List[MessageIn]
        output_mode: str = "file"
        api_endpoint: Optional[str] = None
        preferences_update: Dict[str, Any] = Field(default_factory=dict)
        reference_date: Optional[str] = None

    class PreferencePatch(BaseModel):
        preferences: Dict[str, Any]

    app = FastAPI(
        title="Management Agent",
        description="Automated office agent for extracting todos and summaries.",
        version="0.1.0",
    )

    @app.get("/health")
    def health() -> Dict[str, Any]:
        return {
            "status": "ok",
            "langgraph_available": LANGGRAPH_AVAILABLE,
            "memory_path": str(DEFAULT_MEMORY_PATH),
        }

    @app.post("/run")
    def run_agent(request: RunRequest) -> Dict[str, Any]:
        try:
            return run_management_agent(
                messages=[message.model_dump() for message in request.messages],
                output_mode=request.output_mode,
                api_endpoint=request.api_endpoint,
                preferences_update=request.preferences_update,
                reference_date=request.reference_date,
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/preferences")
    def get_preferences() -> Dict[str, Any]:
        return MemoryStore().get_preferences()

    @app.put("/preferences")
    def update_preferences(patch: PreferencePatch) -> Dict[str, Any]:
        return MemoryStore().update_preferences(patch.preferences)

    @app.get("/summaries/latest")
    def latest_summary() -> Dict[str, Any]:
        summary = MemoryStore().latest_summary()
        if not summary:
            raise HTTPException(status_code=404, detail="No summary generated yet")
        return summary

else:
    app = None

