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
      task_creator.py
      summarizer.py
  data/
    sample_messages.json
  docs/
    requirements.md
    technical_design.md
    test_cases.md
    acceptance_report.md
  tests/
```

## API

- `GET /health`
- `POST /run`
- `GET /preferences`
- `PUT /preferences`
- `GET /summaries/latest`

## 默认输出

- 任务：`data/tasks.jsonl`
- 摘要：`data/summaries/daily_summary_<date>.md`
- 记忆：`data/memory.json`
