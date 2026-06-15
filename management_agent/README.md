# 自动化办公 Agent

这是一个基于 LangGraph 编排、FastAPI 部署的自动化办公 Agent。它可以读取邮件/消息，提取待办事项，按优先级创建任务，并生成每日工作摘要。

## 快速开始

```bash
cd management_agent
python -m pip install -r requirements.txt
uvicorn app.main:app --reload
```

访问健康检查：

```bash
curl http://127.0.0.1:8000/health
```

运行示例：

```bash
python -m app.graph
```

运行测试：

```bash
python -m unittest discover -s tests
```

## 目录结构

```text
management_agent/
  app/
    graph.py
    main.py
    memory.py
    models.py
    priority.py
    tools/
      email_parser.py
      imap_fetcher.py
      mail_reporter.py
      task_creator.py
      summarizer.py
  data/
    sample_messages.json
    netease_email.example.json
  docs/
  tests/
```

## API

- `GET /health`
- `POST /run`
- `POST /run/163-mail`
- `POST /memory/clear`
- `GET /preferences`
- `PUT /preferences`
- `GET /summaries/latest`

## 大模型接入

项目已支持 OpenAI-compatible 大模型 API，默认模型：

```text
doubao-seed-2-0-lite-260215
```

默认读取工作目录下的 `.env`：

```text
D:\PycharmProjects\agent\.env
```

常用配置：

```text
OPENAI_API_KEY=...
OPENAI_BASE_URL=...
```

LLM runtime policy:
- Default: `enable_llm=true`, `fallback_to_rules=false`.
- Default timeout: `LLM_TIMEOUT_SECONDS=120`.
- In default mode, successful LLM classifications are not overwritten by keyword rules.
- Use `fallback_to_rules=true` only when you explicitly want the rule engine to run after an LLM failure.
- Use `enable_llm=false` to force the rule-based implementation.

LLM 默认启用，用于待办抽取、邮件分类、单封邮件摘要和区间总体概览。默认 strict LLM 模式不会用关键词规则覆盖模型结果；如果需要 LLM 失败时改用规则引擎，请显式传 `fallback_to_rules=true`。请求中可传 `enable_llm=false` 强制使用规则模式。

详细说明见：`docs/llm_integration.md`。

## 163 邮箱读取

网易 163 邮箱接入使用 IMAP，默认连接 `imap.163.com:993`。建议在 163 邮箱设置中开启 IMAP 服务，并使用客户端授权码作为 `auth_code`。

`date_from` 和 `date_to` 均不传时，默认读取当天全天邮件；只传其中一个日期时，按单日读取；同时传入时，按包含起止日期的范围批量读取。

可以把邮箱配置放在 `data/netease_email.json`，该文件已加入 `.gitignore`。可参考 `data/netease_email.example.json`。

```json
{
  "email": "your_account@163.com",
  "key": "your_client_auth_code"
}
```

也兼容：

```json
{
  "email_address": "your_account@163.com",
  "auth_code": "your_client_auth_code"
}
```

配置文件存在后，请求体可以不再传邮箱和授权码：

```json
{
  "date_from": "2026-06-12",
  "date_to": "2026-06-12",
  "output_mode": "file",
  "generate_mail_report": true,
  "report_formats": ["txt", "xls"]
}
```

也可以直接在请求体传：

```json
{
  "email_address": "your_account@163.com",
  "auth_code": "your_client_auth_code",
  "date_from": "2026-06-12",
  "date_to": "2026-06-12",
  "mailbox": "INBOX",
  "output_mode": "file",
  "generate_mail_report": true,
  "report_formats": ["txt", "xls"],
  "preferences_update": {
    "default_owner": "me"
  }
}
```

系统会在登录后发送 IMAP `ID` 客户端标识，降低网易邮箱返回 `Unsafe Login` 的概率。如果仍然返回 `Unsafe Login`，通常需要在网页版邮箱完成安全验证、确认 IMAP/SMTP 已开启、使用客户端授权码，并根据网易提示联系邮箱客服。

## 邮件区间报告

读取 163 邮箱时，`generate_mail_report` 默认为 `true`。系统会对区间内所有邮件分类，并对有价值邮件生成单封精简摘要，同时输出区间总体概览。

分类包括：

- 工作邮件
- 求职/招聘邮件
- 垃圾/营销邮件
- 账号安全邮件
- 财务/账单邮件
- 通知邮件
- 个人邮件
- 其他邮件

导出格式：

- `txt`
- `xls`

默认输出目录：

```text
data/mail_reports/
```

`.xls` 使用 Excel 可打开的 HTML 表格格式，无需额外依赖。

## 默认输出

- 任务：`data/tasks.jsonl`
- 每日工作摘要：`data/summaries/daily_summary_<date>.md`
- 邮件区间报告：`data/mail_reports/`
- 记忆：`data/memory.json`

## 清除记忆

默认清除已处理邮件、任务历史和摘要历史，并保留用户偏好：

```json
{}
```

清除全部运行记忆并重置偏好：

```json
{
  "clear_processed": true,
  "clear_task_history": true,
  "clear_summaries": true,
  "reset_preferences": true
}
```
