# LLM Integration

## Overview

The project now supports an OpenAI-compatible LLM provider. The default model is:

```text
doubao-seed-2-0-lite-260215
```

The current integration is LLM-first:

- Todo extraction from messages and emails.
- Mail classification.
- Valuable mail summarization.
- Mail date-range overview report.

When `enable_llm=true`, successful LLM output is treated as the final semantic judgment. The workflow only performs structural normalization, such as validating categories, confidence ranges, and export fields. It does not use keyword rules to overwrite the LLM classification.

If the LLM call fails or the configuration is missing, the default behavior is to return an error. Set `fallback_to_rules=true` only when you explicitly want the older rule-based engine as a backup.

## Environment Variables

The client reads `.env` from the workspace root first:

```text
D:\PycharmProjects\agent\.env
```

Supported keys:

```text
OPENAI_API_KEY=...
OPENAI_BASE_URL=...
```

Also supported:

```text
DOUBAO_API_KEY=...
DOUBAO_BASE_URL=...
ARK_API_KEY=...
ARK_BASE_URL=...
LLM_API_KEY=...
LLM_BASE_URL=...
DOUBAO_MODEL=doubao-seed-2-0-lite-260215
LLM_TIMEOUT_SECONDS=120
```

`OPENAI_BASE_URL` can be either the base API path or the full chat completions path. For example:

```text
https://example.com/api/v3
https://example.com/api/v3/chat/completions
```

## API Usage

LLM is enabled by default.

For manual messages:

```json
{
  "messages": [
    {
      "message_id": "m1",
      "sender": "pm@example.com",
      "subject": "Proposal review",
      "body": "Please review the customer proposal today and send risks."
    }
  ],
  "enable_llm": true,
  "fallback_to_rules": false
}
```

For 163 mail:

```json
{
  "date_from": "2026-06-13",
  "date_to": "2026-06-13",
  "enable_llm": true,
  "fallback_to_rules": false,
  "generate_mail_report": true,
  "report_formats": ["txt", "xls"]
}
```

To force rule-based mode:

```json
{
  "enable_llm": false
}
```

To allow rule fallback only when the LLM fails:

```json
{
  "enable_llm": true,
  "fallback_to_rules": true
}
```

## LLM-Core Behavior

- `enable_llm=true`, `fallback_to_rules=false`: strict LLM mode. Missing config or LLM failures return an API error.
- `enable_llm=true`, `fallback_to_rules=true`: LLM first, then rule fallback. The API response `errors` field records fallback details.
- `enable_llm=false`: force the rule-based implementation.
- Keyword-based spam/security overrides are not applied after a successful LLM report. If the model misclassifies an email, improve the LLM prompt, examples, model choice, or add a feedback/memory loop instead of silently rewriting the result with rules.

## Timeout Notes

Mail report generation may require several LLM calls for a date range. The implementation batches messages in small groups to reduce single-call latency, and the default LLM timeout is 120 seconds.

If the provider is slow for a large mailbox range, increase the timeout in the workspace `.env` and restart FastAPI:

```text
LLM_TIMEOUT_SECONDS=180
```

## Implementation Files

- `app/llm_client.py`
- `app/tools/llm_enhancer.py`
- `app/graph.py`
- `app/main.py`
- `tests/test_llm_client.py`
- `tests/test_llm_enhancer.py`
