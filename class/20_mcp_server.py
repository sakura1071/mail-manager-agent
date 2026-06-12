"""
一个简单的 MCP Server：笔记管理工具
提供 3 个工具：创建笔记、查看笔记列表、搜索笔记
"""
import json
import os
from datetime import datetime
from mcp.server.fastmcp import FastMCP

# 创建 MCP Server 实例
mcp = FastMCP("note-manager")

# 笔记存储（简单用 JSON 文件）
NOTES_FILE = "notes.json"

def load_notes() -> list:
    if os.path.exists(NOTES_FILE):
        with open(NOTES_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return []

def save_notes(notes: list):
    with open(NOTES_FILE, "w", encoding="utf-8") as f:
        json.dump(notes, f, ensure_ascii=False, indent=2)

# ========== 定义工具 ==========

@mcp.tool()
def create_note(title: str, content: str, tags: str = "") -> str:
    """创建一条新笔记。
    
    Args:
        title: 笔记标题
        content: 笔记内容
        tags: 标签，用逗号分隔（可选）
    """
    notes = load_notes()
    note = {
        "id": len(notes) + 1,
        "title": title,
        "content": content,
        "tags": [t.strip() for t in tags.split(",") if t.strip()],
        "created_at": datetime.now().isoformat(),
    }
    notes.append(note)
    save_notes(notes)
    return f"笔记创建成功！ID: {note['id']}, 标题: {title}"

@mcp.tool()
def list_notes() -> str:
    """列出所有笔记的标题和摘要。"""
    notes = load_notes()
    if not notes:
        return "暂无笔记。"
    
    output = f"共 {len(notes)} 条笔记：\n\n"
    for note in notes:
        preview = note["content"][:50] + "..." if len(note["content"]) > 50 else note["content"]
        tags = ", ".join(note["tags"]) if note["tags"] else "无"
        output += f"[{note['id']}] {note['title']}\n"
        output += f"    摘要: {preview}\n"
        output += f"    标签: {tags}\n"
        output += f"    时间: {note['created_at'][:10]}\n\n"
    return output

@mcp.tool()
def search_notes(keyword: str) -> str:
    """按关键词搜索笔记，在标题和内容中匹配。
    
    Args:
        keyword: 搜索关键词
    """
    notes = load_notes()
    results = [
        n for n in notes 
        if keyword.lower() in n["title"].lower() or keyword.lower() in n["content"].lower()
    ]
    
    if not results:
        return f"未找到包含 '{keyword}' 的笔记。"
    
    output = f"找到 {len(results)} 条相关笔记：\n\n"
    for note in results:
        output += f"[{note['id']}] {note['title']}\n{note['content'][:100]}\n\n"
    return output

# ========== 定义资源（Resources） ==========

@mcp.resource("notes://summary")
def get_notes_summary() -> str:
    """获取笔记的统计摘要"""
    notes = load_notes()
    if not notes:
        return "暂无笔记数据。"
    
    all_tags = []
    for n in notes:
        all_tags.extend(n["tags"])
    
    unique_tags = set(all_tags)
    
    return f"""笔记统计：
- 总数: {len(notes)} 条
- 标签: {', '.join(unique_tags) if unique_tags else '无'}
- 最新笔记: {notes[-1]['title']}
- 创建时间范围: {notes[0]['created_at'][:10]} ~ {notes[-1]['created_at'][:10]}"""

# ========== 启动服务 ==========

if __name__ == "__main__":
    # 使用 stdio 方式运行（适合本地开发）
    mcp.run(transport="stdio")
