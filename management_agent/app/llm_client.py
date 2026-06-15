"""OpenAI-compatible LLM client used by the agent."""

from __future__ import annotations

import json
import os
import re
import socket
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional


DEFAULT_LLM_MODEL = "doubao-seed-2-0-lite-260215"
DEFAULT_TIMEOUT_SECONDS = 120


@dataclass
class LLMConfig:
    api_key: str = ""
    base_url: str = ""
    model: str = DEFAULT_LLM_MODEL
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key and self.base_url and self.model)


class LLMClient:
    def __init__(self, config: LLMConfig) -> None:
        self.config = config

    @classmethod
    def from_env(cls, env_path: Optional[str | Path] = None) -> "LLMClient":
        env = _load_env_files(env_path)
        api_key = _first_value(
            env,
            [
                "DOUBAO_API_KEY",
                "LLM_API_KEY",
                "ARK_API_KEY",
                "OPENAI_API_KEY",
                "OPENAI_PLAN_API_KEY",
            ],
        )
        base_url = _first_value(
            env,
            [
                "DOUBAO_BASE_URL",
                "LLM_BASE_URL",
                "ARK_BASE_URL",
                "OPENAI_BASE_URL",
                "OPENAI_PLAN_URL",
                "OPENAI_API_BASE",
            ],
        )
        model = _first_value(
            env,
            ["DOUBAO_MODEL", "LLM_MODEL", "OPENAI_MODEL"],
        ) or DEFAULT_LLM_MODEL
        timeout = _first_value(env, ["LLM_TIMEOUT_SECONDS", "OPENAI_TIMEOUT_SECONDS"])
        return cls(
            LLMConfig(
                api_key=api_key,
                base_url=base_url,
                model=model,
                timeout_seconds=int(timeout) if str(timeout).isdigit() else DEFAULT_TIMEOUT_SECONDS,
            )
        )

    @property
    def is_configured(self) -> bool:
        return self.config.is_configured

    def chat(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.1,
        max_tokens: int = 2000,
    ) -> str:
        if not self.is_configured:
            raise RuntimeError("LLM is not configured")

        payload = {
            "model": self.config.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            _chat_completions_url(self.config.base_url),
            data=data,
            headers={
                "Authorization": f"Bearer {self.config.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(
                request,
                timeout=self.config.timeout_seconds,
            ) as response:
                body = response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")
            raise RuntimeError(f"LLM HTTP {exc.code}: {detail[:500]}") from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, (TimeoutError, socket.timeout)):
                raise RuntimeError(
                    f"LLM request timed out after {self.config.timeout_seconds} seconds"
                ) from exc
            raise RuntimeError(f"LLM request failed: {exc.reason}") from exc
        except (TimeoutError, socket.timeout) as exc:
            raise RuntimeError(
                f"LLM request timed out after {self.config.timeout_seconds} seconds"
            ) from exc

        parsed = json.loads(body)
        return parsed["choices"][0]["message"]["content"]

    def chat_json(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.1,
        max_tokens: int = 2000,
    ) -> Any:
        content = self.chat(
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return parse_json_content(content)


def parse_json_content(content: str) -> Any:
    text = (content or "").strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, flags=re.IGNORECASE | re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start_candidates = [index for index in [text.find("{"), text.find("[")] if index >= 0]
        if not start_candidates:
            raise
        start = min(start_candidates)
        end = max(text.rfind("}"), text.rfind("]"))
        if end <= start:
            raise
        return json.loads(text[start : end + 1])


def _load_env_files(env_path: Optional[str | Path]) -> Dict[str, str]:
    values: Dict[str, str] = dict(os.environ)
    paths: List[Path] = []
    if env_path:
        paths.append(Path(env_path))
    app_dir = Path(__file__).resolve().parents[1]
    workspace_dir = Path(__file__).resolve().parents[2]
    paths.extend([workspace_dir / ".env", app_dir / ".env"])

    for path in paths:
        if not path.exists():
            continue
        for raw_line in path.read_text(encoding="utf-8-sig", errors="ignore").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def _first_value(env: Dict[str, str], keys: List[str]) -> str:
    for key in keys:
        value = env.get(key)
        if value:
            return value
    return ""


def _chat_completions_url(base_url: str) -> str:
    url = (base_url or "").strip().rstrip("/")
    if not url:
        return url
    if url.endswith("/chat/completions"):
        return url
    return f"{url}/chat/completions"
