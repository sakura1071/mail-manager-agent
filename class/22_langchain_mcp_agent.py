"""
将 MCP Server 的工具接入 LangChain Agent
（简化版示例，展示思路）
"""
import os
import asyncio
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_core.tools import tool
from langgraph.prebuilt import create_react_agent

load_dotenv()

llm = ChatOpenAI(
    model="doubao-seed-2-0-lite-260215",
    temperature=0,
    api_key=os.getenv("OPENAI_API_KEY"),
    base_url=os.getenv("OPENAI_BASE_URL"),
)

# 把 MCP 工具包装为 LangChain 工具
# （实际项目中可以用 langchain-mcp-adapters 库自动适配）

@tool
def create_note(title: str, content: str, tags: str = "") -> str:
    """创建一条新笔记。title: 标题, content: 内容, tags: 标签（逗号分隔）"""
    # 这里实际会通过 MCP Client 调用 MCP Server
    # 简化演示直接调用
    import json
    from datetime import datetime
    
    notes_file = "notes.json"
    notes = json.load(open(notes_file)) if os.path.exists(notes_file) else []
    note = {
        "id": len(notes) + 1,
        "title": title,
        "content": content,
        "tags": [t.strip() for t in tags.split(",") if t.strip()],
        "created_at": datetime.now().isoformat(),
    }
    notes.append(note)
    with open(notes_file, "w") as f:
        json.dump(notes, f, ensure_ascii=False, indent=2)
    return f"笔记 '{title}' 创建成功！"

@tool
def search_notes(keyword: str) -> str:
    """搜索笔记。keyword: 搜索关键词"""
    import json
    notes_file = "notes.json"
    if not os.path.exists(notes_file):
        return "暂无笔记。"
    notes = json.load(open(notes_file))
    results = [n for n in notes if keyword in n["title"] or keyword in n["content"]]
    if not results:
        return f"未找到包含 '{keyword}' 的笔记。"
    return "\n".join(f"[{n['id']}] {n['title']}: {n['content'][:80]}" for n in results)

@tool
def list_notes() -> str:
    """列出所有笔记。"""
    import json
    notes_file = "notes.json"
    if not os.path.exists(notes_file):
        return "暂无笔记。"
    notes = json.load(open(notes_file))
    if not notes:
        return "暂无笔记。"
    return "\n".join(f"[{n['id']}] {n['title']} ({n['created_at'][:10]})" for n in notes)

# 创建 Agent
agent = create_react_agent(
    model=llm,
    tools=[create_note, search_notes, list_notes],
    prompt="""你是一个智能笔记助手，帮用户管理笔记。
你可以创建笔记、搜索笔记、查看笔记列表。
当用户分享知识或想法时，主动建议保存为笔记。""",
)

def chat(user_input: str):
    result = agent.invoke(
        {"messages": [{"role": "user", "content": user_input}]},
    )
    return result["messages"][-1].content

if __name__ == "__main__":
    print(chat("帮我创建一条笔记，标题是'Agent开发心得'，内容是：Agent的核心是让LLM能调用外部工具"))
    print()
    print(chat("我之前记了什么笔记？"))
    print()
    print(chat("搜索一下关于Agent的笔记"))
