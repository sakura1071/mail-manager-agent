"""Text cleaning helpers for email bodies and summaries."""

from __future__ import annotations

import html
import re


NON_CONTENT_TAGS_RE = re.compile(
    r"(?is)<(style|script|head|noscript|svg|canvas|template|iframe)[^>]*>.*?</\1>"
)
COMMENT_RE = re.compile(r"(?is)<!--.*?-->")
IMG_RE = re.compile(r"(?is)<img\b[^>]*>")
HIDDEN_BLOCK_RE = re.compile(
    r'(?is)<([a-z0-9]+)\b[^>]*(?:display\s*:\s*none|visibility\s*:\s*hidden)[^>]*>.*?</\1>'
)
BLOCK_TAG_RE = re.compile(
    r"(?is)</?(p|div|section|article|header|footer|table|tr|td|li|ul|ol|br|h[1-6])\b[^>]*>"
)
TAG_RE = re.compile(r"(?is)<[^>]+>")
CSS_DECL_RE = re.compile(
    r"(?is)\b(?:display|visibility|font(?:-family|-size|-weight)?|line-height|"
    r"width|height|min-width|max-width|min-height|max-height|background(?:-color)?|"
    r"color|padding(?:-[a-z]+)?|margin(?:-[a-z]+)?|border(?:-[a-z]+)?|"
    r"text-align|vertical-align|float|position|left|right|top|bottom|"
    r"mso-[a-z-]+|-webkit-[a-z-]+)\s*:\s*[^{};。；]{0,120}[;}]"
)
CSS_SELECTOR_BLOCK_RE = re.compile(
    r"(?is)(?:^|\s)[.#]?[a-z][\w.-]*(?:\s+[.#]?[a-z][\w.-]*){0,5}\s*"
    r"\{[^{}]*(?:display|font|width|height|color|background|margin|padding|border)[^{}]*\}"
)


def html_to_visible_text(value: str) -> str:
    """Convert HTML email content into visible text only."""
    text = value or ""
    text = COMMENT_RE.sub(" ", text)
    text = NON_CONTENT_TAGS_RE.sub(" ", text)
    text = HIDDEN_BLOCK_RE.sub(" ", text)
    text = IMG_RE.sub(" ", text)
    text = BLOCK_TAG_RE.sub("\n", text)
    text = TAG_RE.sub(" ", text)
    return sanitize_visible_text(html.unescape(text))


def sanitize_visible_text(value: str) -> str:
    """Remove CSS/layout noise from text that should be human-readable."""
    text = value or ""
    text = _remove_at_rule_blocks(text)
    text = CSS_SELECTOR_BLOCK_RE.sub(" ", text)
    text = CSS_DECL_RE.sub(" ", text)
    text = re.sub(r"(?is)\b(?:important|!important)\b", " ", text)
    text = re.sub(r"(?is)\bntes-edm-[a-z0-9_-]+\b", " ", text)
    text = re.sub(r"(?is)\b(?:screen|device-width|device-height|pixel-ratio)\b", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _remove_at_rule_blocks(text: str) -> str:
    result = text or ""
    for token in ("@media", "@font-face", "@keyframes", "@supports", "@page"):
        result = _remove_token_blocks(result, token)
    return result


def _remove_token_blocks(text: str, token: str) -> str:
    lower_token = token.lower()
    cursor = 0
    pieces = []
    lowered = text.lower()
    while True:
        start = lowered.find(lower_token, cursor)
        if start < 0:
            pieces.append(text[cursor:])
            break
        pieces.append(text[cursor:start])
        end = _find_css_block_end(text, start)
        cursor = end
    return "".join(pieces)


def _find_css_block_end(text: str, start: int) -> int:
    depth = 0
    saw_brace = False
    index = start
    while index < len(text):
        char = text[index]
        if char == "{":
            depth += 1
            saw_brace = True
        elif char == "}":
            depth -= 1
            if saw_brace and depth <= 0:
                return index + 1
        elif not saw_brace and char in "\r\n":
            return index + 1
        index += 1
    return len(text)
