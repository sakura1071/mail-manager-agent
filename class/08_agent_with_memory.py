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

@tool
def get_weather(city: str) -> str:
    """查询指定城市的当前天气信息。"""
    weather_data = {
        "北京": "晴，15-25°C",
        "上海": "多云，18-22°C",
    }
    return weather_data.get(city, f"暂无 {city} 的天气数据")

# 创建记忆存储
memory = MemorySaver()

# 创建带记忆的 Agent
agent = create_react_agent(
    model=llm,
    tools=[get_weather],
    prompt="你是一个友好的助手。记住用户告诉你的所有信息。",
    checkpointer=memory,  # 添加记忆
)

def chat(user_input: str, thread_id: str = "default"):
    """带记忆的对话"""
    result = agent.invoke(
        {"messages": [{"role": "user", "content": user_input}]},
        config={"configurable": {"thread_id": thread_id}},  # 通过 thread_id 区分不同会话
    )
    return result["messages"][-1].content

# 测试多轮对话
if __name__ == "__main__":
    # 同一个会话（thread_id 相同）
    print("AI:", chat("我叫小明，我在北京工作", "session_1"))
    print("AI:", chat("我工作的城市天气怎么样？", "session_1"))  # 它应该能记住你在北京
    print("AI:", chat("我叫什么名字？", "session_1"))  # 它应该能记住你叫小明
    
    # 不同的会话（thread_id 不同）
    print("AI:", chat("我叫什么名字？", "session_2"))  # 这个会话不知道你叫什么
