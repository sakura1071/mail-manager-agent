import os
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_core.tools import tool
from langgraph.prebuilt import create_react_agent
from langgraph.checkpoint.memory import MemorySaver

load_dotenv()

llm = ChatOpenAI(
    model="doubao-seed-2-0-lite-260215",
    temperature=0,
    api_key=os.getenv("OPENAI_API_KEY"),
    base_url=os.getenv("OPENAI_BASE_URL"),
)

# ========== 工具集 ==========

@tool
def search_web(query: str) -> str:
    """搜索互联网获取最新信息。当需要查找你不确定的事实、最新新闻、实时数据时使用。"""
    # 实际项目中接入 Tavily、SerpAPI 等搜索 API
    print(f"\n[Debug] 实际接收到的搜索词是: '{query}'") # <--- 加上这行调试输出
    # 这里用模拟数据演示
    mock_results = {
        "AI": "2025年AI领域最大的突破包括：多模态大模型性能大幅提升，AI Agent 进入实用化阶段...",
        "Python": "Python 3.13 版本已发布，新增多项性能优化和语法改进...",
        "default": f"搜索 '{query}' 的结果：找到若干相关网页...",
    }
    for key in mock_results:
        if key.lower() in query.lower():
            return mock_results[key]
    return mock_results["default"]

@tool
def summarize_url(url: str) -> str:
    """获取并总结指定 URL 网页的内容。"""
    # 实际项目中用 requests + BeautifulSoup 抓取网页
    return f"网页 {url} 的内容摘要：这是一篇关于技术的文章..."

@tool
def calculate(expression: str) -> str:
    """进行数学计算。"""
    try:
        return str(eval(expression))
    except:
        return "计算出错"

# ========== 创建 Agent ==========

SYSTEM_PROMPT = """你是一个智能搜索问答助手。

## 工作方式
1. 对于你确定的知识，直接回答
2. 对于不确定的、需要最新信息的问题，先用搜索工具查找
3. 回答时注明信息来源
4. 如果搜索结果不够，告诉用户你能找到的信息

## 回答风格
- 简洁明了，重点突出
- 用列表或表格组织复杂信息
- 必要时给出进一步了解的建议
"""

memory = MemorySaver()

agent = create_react_agent(
    model=llm,
    tools=[search_web, summarize_url, calculate],
    prompt=SYSTEM_PROMPT,
    checkpointer=memory,
)

# ========== 交互式运行 ==========

def main():
    print("=" * 50)
    print("  智能搜索问答 Agent（输入 quit 退出）")
    print("=" * 50)
    
    thread_id = "search_session"
    
    while True:
        user_input = input("\n你: ").strip()
        if user_input.lower() in ["quit", "exit", "q"]:
            break
        
        result = agent.invoke(
            {"messages": [{"role": "user", "content": user_input}]},
            config={"configurable": {"thread_id": thread_id}},
        )
        
        print(f"\nAI: {result['messages'][-1].content}")

if __name__ == "__main__":
    main()
