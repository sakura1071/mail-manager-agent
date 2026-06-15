# 自动化办公 Agent 技术方案

## 1. 总体架构

系统采用“工具 + 记忆 + LangGraph 工作流 + FastAPI API”的结构。

```text
Client/API
   |
FastAPI
   |
LangGraph Workflow
  |
   +-- MemoryStore
   +-- IMAP163MailFetcherTool
   +-- EmailParserTool
   +-- TaskCreatorTool
   +-- SummaryGeneratorTool
   |
Local files / Optional external task API
```

## 2. 模块设计

### 2.1 数据模型

位置：`app/models.py`

- `Message`：输入邮件/消息。
- `TodoItem`：从消息中提取的待办事项。
- `TaskRecord`：创建后的任务记录。
- `DailySummary`：每日工作摘要。
- `AgentResult`：流程输出结果。

所有核心模型使用 `dataclass`，避免核心逻辑强依赖 FastAPI/Pydantic，部署层再使用 Pydantic schema。

### 2.2 邮件解析工具

位置：`app/tools/email_parser.py`

职责：

- 标准化输入消息。
- 分句和筛选包含动作关键词的文本。
- 提取截止时间。
- 调用优先级评分器生成优先级。
- 输出 `TodoItem` 列表。

### 2.2.1 网易 163 IMAP 读取工具

位置：`app/tools/imap_fetcher.py`

职责：

- 使用 IMAP over SSL 连接网易 163 邮箱，默认 `imap.163.com:993`。
- 支持 `date_from` 和 `date_to` 日期范围批量读取邮件。
- 日期范围为空时默认读取当天全天邮件。
- IMAP 搜索条件使用 `SINCE <date_from>` 和 `BEFORE <date_to + 1 day>`，因此业务语义是包含起止日期。
- 支持从 `data/netease_email.json` 读取邮箱地址和授权码，兼容 `email_address/auth_code` 与 `email/key` 字段。
- 登录后发送 IMAP `ID` 客户端标识，兼容网易邮箱的安全登录检查。
- 邮箱选择时优先尝试请求的邮箱名；只读选择失败后 fallback 到普通 `SELECT`，并尝试服务器 `LIST` 返回的邮箱名。
- 将 RFC822 邮件解析为内部 `Message` 模型。
- 优先解析纯文本正文，HTML 邮件会做基础标签清理。
- 对 UTF-8 被误按 Latin-1/CP1252 解码的中文内容做轻量修复。
- 读取到的邮件继续复用现有 LangGraph Agent 流程。

### 2.3 优先级评分

位置：`app/priority.py`

职责：

- 根据内置关键词、截止时间、用户自定义关键词计算优先级。
- 输出可解释的 `priority_reason`。

排序规则：

1. `high` 优先。
2. `medium` 次之。
3. `low` 最后。
4. 同优先级下，截止时间更早优先。

### 2.4 任务创建工具

位置：`app/tools/task_creator.py`

职责：

- 将 `TodoItem` 转换为 `TaskRecord`。
- 默认写入 JSONL 文件。
- 在 `output_mode=api` 时提交到外部 API。

### 2.5 摘要生成工具

位置：`app/tools/summarizer.py`

职责：

- 统计当天新消息、待办和任务。
- 生成结构化摘要。
- 输出 Markdown 摘要文件。

### 2.6 记忆系统

位置：`app/memory.py`

职责：

- 读取和写入 `data/memory.json`。
- 保存已处理消息 ID，避免重复处理。
- 保存用户偏好。
- 记录任务历史和摘要历史。

## 3. LangGraph 编排

位置：`app/graph.py`

节点设计：

1. `load_memory`：加载偏好和记忆。
2. `filter_messages`：过滤已处理消息和忽略发件人。
3. `parse_messages`：提取待办并排序。
4. `create_tasks`：创建任务。
5. `summarize`：生成每日摘要。
6. `persist_memory`：写回处理记录、任务历史和摘要历史。

边设计：

```text
START -> load_memory -> filter_messages -> parse_messages -> create_tasks -> summarize -> persist_memory -> END
```

部署环境安装 `langgraph` 后使用真实 `StateGraph`。为保证本地离线测试可运行，代码内提供一个轻量 fallback 顺序执行器；这不改变生产部署的 LangGraph 使用路径。

## 4. FastAPI 部署

位置：`app/main.py`

接口：

- `GET /health`
- `POST /run`
- `POST /run/163-mail`
- `GET /preferences`
- `PUT /preferences`
- `GET /summaries/latest`

启动命令：

```bash
uvicorn app.main:app --reload
```

## 5. 文件输出

默认路径：

- 记忆文件：`data/memory.json`
- 任务文件：`data/tasks.jsonl`
- 摘要目录：`data/summaries`
- 示例消息：`data/sample_messages.json`

## 6. 错误处理

- API 模式缺少 `api_endpoint` 时抛出明确错误。
- 无效消息输入会尽量标准化，不阻断整个流程。
- 流程输出包含 `errors` 字段，便于调用方排查。

## 7. 可扩展点

- 将 `EmailParserTool` 替换为 LLM 结构化抽取。
- 将 `IMAP163MailFetcherTool` 扩展到 Gmail、Outlook、企业邮箱等 IMAP 服务。
- 将 `TaskCreatorTool` 接入 Jira、飞书、多维表格、Todoist。
- 将 `MemoryStore` 替换为 SQLite、Redis 或向量记忆。
- 为 LangGraph 增加人工确认节点、重试节点和条件分支。
