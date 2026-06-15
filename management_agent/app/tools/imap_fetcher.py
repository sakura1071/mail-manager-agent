"""IMAP email fetcher for NetEase 163 mailboxes."""

from __future__ import annotations

import imaplib
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from email.header import decode_header, make_header
from email import policy
from email.parser import BytesParser
from email.utils import parsedate_to_datetime
from typing import Any, Callable, List, Optional, Tuple

from ..models import Message, stable_hash
from ..text_cleaning import html_to_visible_text, sanitize_visible_text


NETEASE_163_IMAP_HOST = "imap.163.com"
NETEASE_163_IMAP_PORT = 993
DEFAULT_MAILBOX = "INBOX"
DEFAULT_CLIENT_ID = (
    '("name" "management-agent" '
    '"version" "0.1.0" '
    '"vendor" "local" '
    '"support-email" "support@example.com")'
)
UNSAFE_LOGIN_TEXT = "Unsafe Login"

_MONTHS = [
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
]


@dataclass(frozen=True)
class DateRange:
    date_from: date
    date_to: date


class IMAP163MailFetcherTool:
    name = "imap_163_mail_fetcher"

    def __init__(
        self,
        imap_factory: Optional[Callable[[str, int], Any]] = None,
    ) -> None:
        self.imap_factory = imap_factory or imaplib.IMAP4_SSL

    def run(
        self,
        email_address: str,
        password: str,
        date_from: Optional[str | date] = None,
        date_to: Optional[str | date] = None,
        imap_host: str = NETEASE_163_IMAP_HOST,
        imap_port: int = NETEASE_163_IMAP_PORT,
        mailbox: str = DEFAULT_MAILBOX,
        limit: Optional[int] = None,
    ) -> List[Message]:
        if not email_address:
            raise ValueError("email_address is required")
        if not password:
            raise ValueError("password or auth_code is required")

        date_range = normalize_date_range(date_from, date_to)
        client = self.imap_factory(imap_host, int(imap_port))
        try:
            self._ensure_ok(client.login(email_address, password), "IMAP login failed")
            self._send_client_id(client)
            selected_mailbox = self._select_mailbox(client, mailbox)
            uids = self._search_uids(client, date_range)
            if limit is not None:
                uids = uids[: max(int(limit), 0)]

            messages: List[Message] = []
            for uid in uids:
                raw_email = self._fetch_rfc822(client, uid)
                if not raw_email:
                    continue
                messages.append(
                    self._parse_message(
                        raw_email=raw_email,
                        uid=uid,
                        account=email_address,
                        mailbox=selected_mailbox,
                        date_range=date_range,
                    )
                )
            return messages
        finally:
            try:
                client.logout()
            except Exception:
                pass

    def _send_client_id(self, client: Any) -> None:
        """Send IMAP ID for providers that reject anonymous client profiles."""
        try:
            if hasattr(client, "xatom"):
                client.xatom("ID", DEFAULT_CLIENT_ID)
            elif hasattr(client, "_simple_command"):
                client._simple_command("ID", DEFAULT_CLIENT_ID)
        except Exception:
            pass

    def _select_mailbox(self, client: Any, requested_mailbox: str) -> str:
        diagnostics: List[str] = []
        candidates = self._mailbox_candidates(client, requested_mailbox)
        for candidate in candidates:
            for readonly in (True, False):
                try:
                    status, data = client.select(candidate, readonly=readonly)
                except TypeError:
                    status, data = client.select(candidate)
                except Exception as exc:
                    diagnostics.append(f"{candidate}: {exc}")
                    continue
                if self._is_ok(status):
                    return candidate
                detail = f"{candidate}: {status!r} {data!r}"
                diagnostics.append(detail)
                if _contains_unsafe_login(data):
                    raise RuntimeError(_unsafe_login_message(detail))

        detail = "; ".join(diagnostics[:5]) if diagnostics else "no mailbox candidates"
        raise RuntimeError(
            f"Cannot select mailbox: {requested_mailbox}. Tried: {', '.join(candidates)}. Detail: {detail}"
        )

    def _mailbox_candidates(self, client: Any, requested_mailbox: str) -> List[str]:
        candidates = [requested_mailbox or DEFAULT_MAILBOX, DEFAULT_MAILBOX, "inbox"]
        try:
            status, data = client.list()
            if self._is_ok(status):
                candidates.extend(_parse_mailbox_names(data or []))
        except Exception:
            pass
        return list(dict.fromkeys(candidate for candidate in candidates if candidate))

    def _search_uids(self, client: Any, date_range: DateRange) -> List[bytes]:
        before = date_range.date_to + timedelta(days=1)
        status, data = client.uid(
            "search",
            None,
            "SINCE",
            to_imap_date(date_range.date_from),
            "BEFORE",
            to_imap_date(before),
        )
        self._ensure_ok((status, data), "IMAP search failed")
        if not data:
            return []
        raw_uids = data[0] or b""
        if isinstance(raw_uids, str):
            raw_uids = raw_uids.encode("ascii")
        return [uid for uid in raw_uids.split() if uid]

    def _fetch_rfc822(self, client: Any, uid: bytes) -> Optional[bytes]:
        status, data = client.uid("fetch", uid, "(RFC822)")
        self._ensure_ok((status, data), f"IMAP fetch failed for UID {uid!r}")
        for item in data or []:
            if isinstance(item, tuple) and len(item) >= 2 and isinstance(item[1], bytes):
                return item[1]
        return None

    def _parse_message(
        self,
        raw_email: bytes,
        uid: bytes,
        account: str,
        mailbox: str,
        date_range: DateRange,
    ) -> Message:
        parsed = BytesParser(policy=policy.default).parsebytes(raw_email)
        subject = decode_header_value(parsed.get("subject"))
        sender = decode_header_value(parsed.get("from"))
        received_at = self._parse_received_at(parsed.get("date"))
        body = extract_message_body(parsed)
        header_message_id = str(parsed.get("message-id") or "").strip()
        uid_text = uid.decode("ascii", errors="ignore")
        if header_message_id:
            message_id = "imap:" + stable_hash([account, header_message_id], length=24)
        else:
            message_id = f"imap:{account}:{mailbox}:{uid_text}"

        return Message(
            message_id=message_id,
            sender=sender,
            subject=subject,
            body=body,
            received_at=received_at,
            channel="email",
            metadata={
                "provider": "netease_163",
                "imap_host": NETEASE_163_IMAP_HOST,
                "mailbox": mailbox,
                "imap_uid": uid_text,
                "header_message_id": header_message_id,
                "date_from": date_range.date_from.isoformat(),
                "date_to": date_range.date_to.isoformat(),
            },
        )

    @staticmethod
    def _parse_received_at(value: Optional[str]) -> Optional[str]:
        if not value:
            return None
        try:
            return parsedate_to_datetime(value).isoformat()
        except (TypeError, ValueError, IndexError, AttributeError):
            return str(value)

    @staticmethod
    def _ensure_ok(result: Tuple[Any, Any], message: str) -> None:
        status = result[0]
        if not IMAP163MailFetcherTool._is_ok(status):
            raise RuntimeError(message)

    @staticmethod
    def _is_ok(status: Any) -> bool:
        normalized = status.decode("ascii", errors="ignore") if isinstance(status, bytes) else status
        return str(normalized).upper() == "OK"


def normalize_date_range(
    date_from: Optional[str | date] = None,
    date_to: Optional[str | date] = None,
) -> DateRange:
    start = _coerce_date(date_from)
    end = _coerce_date(date_to)
    if start is None and end is None:
        today = date.today()
        start = today
        end = today
    elif start is None:
        start = end
    elif end is None:
        end = start

    if start is None or end is None:
        raise ValueError("Invalid date range")
    if start > end:
        raise ValueError("date_from must be earlier than or equal to date_to")
    return DateRange(date_from=start, date_to=end)


def to_imap_date(value: date) -> str:
    return f"{value.day:02d}-{_MONTHS[value.month - 1]}-{value.year}"


def extract_message_body(message: Any) -> str:
    body_part = message.get_body(preferencelist=("plain", "html"))
    if body_part is not None:
        content = body_part.get_content()
        content_type = body_part.get_content_type()
    else:
        content = message.get_content() if hasattr(message, "get_content") else ""
        content_type = message.get_content_type() if hasattr(message, "get_content_type") else ""

    text = str(content or "")
    if content_type == "text/html":
        text = html_to_visible_text(text)
    else:
        text = sanitize_visible_text(text)
    return repair_mojibake(re.sub(r"\s+", " ", text).strip())


def decode_header_value(value: Any) -> str:
    if not value:
        return ""
    try:
        decoded = str(make_header(decode_header(str(value))))
    except Exception:
        decoded = str(value)
    return repair_mojibake(decoded)


def repair_mojibake(text: str) -> str:
    if not text:
        return text
    original_cjk = _cjk_count(text)
    for encoding in ("latin1", "cp1252"):
        try:
            repaired = text.encode(encoding).decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            continue
        if _cjk_count(repaired) > original_cjk:
            return repaired
    return text


def _cjk_count(text: str) -> int:
    return sum(1 for char in text if "\u4e00" <= char <= "\u9fff")


def _parse_mailbox_names(lines: List[Any]) -> List[str]:
    names: List[str] = []
    for line in lines:
        if not line:
            continue
        text = line.decode("utf-8", errors="replace") if isinstance(line, bytes) else str(line)
        quoted_parts = re.findall(r'"((?:\\"|[^"])*)"', text)
        if quoted_parts:
            names.append(quoted_parts[-1].replace(r"\"", '"'))
            continue
        parts = text.split()
        if parts:
            names.append(parts[-1])
    return names


def _contains_unsafe_login(data: Any) -> bool:
    if isinstance(data, (list, tuple)):
        return any(_contains_unsafe_login(item) for item in data)
    if isinstance(data, bytes):
        text = data.decode("utf-8", errors="ignore")
    else:
        text = str(data)
    return UNSAFE_LOGIN_TEXT.lower() in text.lower()


def _unsafe_login_message(detail: str) -> str:
    return (
        "NetEase 163 IMAP rejected this session as Unsafe Login. "
        "The mailbox name is not the root cause. Please verify that IMAP/SMTP is enabled, "
        "use the 163 client authorization code instead of the web password, "
        "log in to webmail once to pass security verification, and retry from the same network. "
        "If it still fails, contact NetEase support at kefu@188.com. "
        f"Server detail: {detail}"
    )


def _coerce_date(value: Optional[str | date]) -> Optional[date]:
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    return datetime.strptime(str(value), "%Y-%m-%d").date()
