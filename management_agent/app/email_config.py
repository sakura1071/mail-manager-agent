"""Credential loading helpers for NetEase 163 email integration."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional


BASE_DIR = Path(__file__).resolve().parents[1]
DEFAULT_NETEASE_EMAIL_CONFIG_PATH = BASE_DIR / "data" / "netease_email.json"


def load_netease_email_config(
    path: Optional[str | Path] = None,
) -> Dict[str, Any]:
    target = Path(path or DEFAULT_NETEASE_EMAIL_CONFIG_PATH)
    if not target.exists():
        return {}

    text = target.read_text(encoding="utf-8-sig").strip()
    if not text:
        return {}

    try:
        raw = json.loads(text)
    except json.JSONDecodeError:
        raw = _parse_key_value_text(text)

    if not isinstance(raw, dict):
        raise ValueError("netease email config must be a JSON object")

    return normalize_netease_email_config(raw)


def normalize_netease_email_config(raw: Dict[str, Any]) -> Dict[str, Any]:
    config = dict(raw)
    email_address = (
        config.get("email_address")
        or config.get("email")
        or config.get("username")
        or config.get("account")
    )
    auth_code = (
        config.get("auth_code")
        or config.get("key")
        or config.get("authorization_code")
        or config.get("password")
    )

    normalized: Dict[str, Any] = {}
    if email_address:
        normalized["email_address"] = str(email_address).strip()
    if auth_code:
        normalized["auth_code"] = str(auth_code).strip()

    for key in ("mailbox", "imap_host", "imap_port", "date_from", "date_to", "limit"):
        if config.get(key) not in (None, ""):
            normalized[key] = config[key]
    return normalized


def _parse_key_value_text(text: str) -> Dict[str, str]:
    parsed: Dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        separator = "=" if "=" in line else ":"
        if separator not in line:
            continue
        key, value = line.split(separator, 1)
        parsed[key.strip()] = value.strip().strip('"').strip("'")
    return parsed
