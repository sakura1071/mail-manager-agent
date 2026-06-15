# Memory API

## Endpoint

```text
POST /memory/clear
```

## Request

All fields are optional.

```json
{
  "clear_processed": true,
  "clear_task_history": true,
  "clear_summaries": true,
  "reset_preferences": false
}
```

Fields:

- `clear_processed`: clears processed mail/message IDs. Defaults to `true`.
- `clear_task_history`: clears task creation history. Defaults to `true`.
- `clear_summaries`: clears stored daily summary history. Defaults to `true`.
- `reset_preferences`: resets user preferences to defaults. Defaults to `false`.

## Default Behavior

An empty request body clears runtime memory while keeping preferences:

```json
{}
```

This lets the same mails be processed again without losing user settings.

## Response

```json
{
  "memory_path": "data/memory.json",
  "cleared": {
    "processed_message_ids": true,
    "task_history": true,
    "daily_summaries": true,
    "preferences": false
  },
  "before": {
    "processed_message_ids": 10,
    "task_history": 8,
    "daily_summaries": 3,
    "preferences_reset": false
  },
  "after": {
    "processed_message_ids": 0,
    "task_history": 0,
    "daily_summaries": 0
  },
  "preferences": {}
}
```
