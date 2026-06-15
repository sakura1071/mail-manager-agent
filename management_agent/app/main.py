"""FastAPI deployment entry point."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from .email_config import load_netease_email_config
from .graph import LANGGRAPH_AVAILABLE, run_163_mail_agent, run_management_agent
from .tools.imap_fetcher import DEFAULT_MAILBOX, NETEASE_163_IMAP_HOST, NETEASE_163_IMAP_PORT
from .memory import DEFAULT_MEMORY_PATH, MemoryStore

try:
    from fastapi import FastAPI, HTTPException, Query
    from fastapi.responses import FileResponse, HTMLResponse
    from fastapi.staticfiles import StaticFiles
    from pydantic import BaseModel, Field
except ImportError as exc:  # pragma: no cover - exercised only without deps.
    FastAPI = None
    HTTPException = None
    BaseModel = object
    Field = None
    IMPORT_ERROR = exc
else:
    IMPORT_ERROR = None


BASE_DIR = Path(__file__).resolve().parents[1]
FRONTEND_DIR = BASE_DIR / "frontend"
DATA_DIR = BASE_DIR / "data"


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
        enable_llm: bool = True
        fallback_to_rules: bool = False

    class Netease163RunRequest(BaseModel):
        email_address: Optional[str] = None
        password: Optional[str] = Field(
            default=None,
            description="163 邮箱密码或客户端授权码，推荐使用授权码。",
        )
        auth_code: Optional[str] = Field(
            default=None,
            description="163 邮箱客户端授权码；提供后优先使用。",
        )
        date_from: Optional[str] = Field(
            default=None,
            description="开始日期，格式 YYYY-MM-DD；不填时默认当天。",
        )
        date_to: Optional[str] = Field(
            default=None,
            description="结束日期，格式 YYYY-MM-DD；不填时默认等于开始日期。",
        )
        mailbox: Optional[str] = None
        imap_host: Optional[str] = None
        imap_port: Optional[int] = None
        limit: Optional[int] = Field(
            default=None,
            description="可选调试参数，限制读取邮件数量；生产批处理建议不填。",
        )
        output_mode: str = "file"
        api_endpoint: Optional[str] = None
        preferences_update: Dict[str, Any] = Field(default_factory=dict)
        generate_mail_report: bool = True
        report_formats: List[str] = Field(default_factory=lambda: ["txt"])
        report_output_dir: Optional[str] = None
        enable_llm: bool = True
        fallback_to_rules: bool = False

    class PreferencePatch(BaseModel):
        preferences: Dict[str, Any]

    class ClearMemoryRequest(BaseModel):
        clear_processed: bool = True
        clear_task_history: bool = True
        clear_summaries: bool = True
        reset_preferences: bool = False

    app = FastAPI(
        title="Management Agent",
        description="Automated office agent for extracting todos and summaries.",
        version="0.1.0",
    )
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIR)), name="assets")

    @app.get("/", response_class=HTMLResponse)
    def frontend() -> FileResponse:
        return FileResponse(FRONTEND_DIR / "index.html")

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
                enable_llm=request.enable_llm,
                fallback_to_rules=request.fallback_to_rules,
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/run/163-mail")
    def run_163_mail(request: Netease163RunRequest) -> Dict[str, Any]:
        config = load_netease_email_config()
        email_address = request.email_address or config.get("email_address")
        secret = request.auth_code or request.password or config.get("auth_code")
        mailbox = request.mailbox or config.get("mailbox") or DEFAULT_MAILBOX
        imap_host = request.imap_host or config.get("imap_host") or NETEASE_163_IMAP_HOST
        imap_port = request.imap_port or config.get("imap_port") or NETEASE_163_IMAP_PORT
        date_from = request.date_from or config.get("date_from")
        date_to = request.date_to or config.get("date_to")
        limit = request.limit if request.limit is not None else config.get("limit")
        report_formats = request.report_formats or config.get("report_formats") or ["txt"]
        if isinstance(report_formats, str):
            report_formats = [
                item.strip()
                for item in report_formats.split(",")
                if item.strip()
            ]
        report_output_dir = request.report_output_dir or config.get("report_output_dir")
        generate_mail_report = request.generate_mail_report
        if "generate_mail_report" in config and request.generate_mail_report is True:
            generate_mail_report = str(config.get("generate_mail_report")).lower() not in {
                "0",
                "false",
                "no",
            }
        if not email_address:
            raise HTTPException(
                status_code=400,
                detail="email_address is required in request or data/netease_email.json",
            )
        if not secret:
            raise HTTPException(
                status_code=400,
                detail="password/auth_code/key is required in request or data/netease_email.json",
            )
        try:
            return run_163_mail_agent(
                email_address=email_address,
                password=secret,
                date_from=date_from,
                date_to=date_to,
                mailbox=mailbox,
                imap_host=imap_host,
                imap_port=int(imap_port),
                limit=int(limit) if limit is not None else None,
                output_mode=request.output_mode,
                api_endpoint=request.api_endpoint,
                preferences_update=request.preferences_update,
                generate_mail_report=generate_mail_report,
                report_formats=list(report_formats),
                report_output_dir=report_output_dir,
                enable_llm=request.enable_llm,
                fallback_to_rules=request.fallback_to_rules,
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/preferences")
    def get_preferences() -> Dict[str, Any]:
        return MemoryStore().get_preferences()

    @app.put("/preferences")
    def update_preferences(patch: PreferencePatch) -> Dict[str, Any]:
        return MemoryStore().update_preferences(patch.preferences)

    @app.post("/memory/clear")
    def clear_memory(request: ClearMemoryRequest) -> Dict[str, Any]:
        return MemoryStore().clear(
            clear_processed=request.clear_processed,
            clear_task_history=request.clear_task_history,
            clear_summaries=request.clear_summaries,
            reset_preferences=request.reset_preferences,
        )

    @app.get("/summaries/latest")
    def latest_summary() -> Dict[str, Any]:
        summary = MemoryStore().latest_summary()
        if not summary:
            raise HTTPException(status_code=404, detail="No summary generated yet")
        return summary

    @app.get("/files/download")
    def download_file(path: str = Query(..., min_length=1)) -> FileResponse:
        target = _resolve_download_path(path)
        return FileResponse(target, filename=target.name)

else:
    app = None


def _resolve_download_path(raw_path: str) -> Path:
    target = Path(raw_path)
    if not target.is_absolute():
        target = BASE_DIR / target
    resolved = target.resolve()
    data_root = DATA_DIR.resolve()
    try:
        resolved.relative_to(data_root)
    except ValueError as exc:
        raise HTTPException(status_code=403, detail="Only files under data/ can be downloaded") from exc
    if not resolved.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    return resolved
