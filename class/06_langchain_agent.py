import os
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_core.tools import tool
from langgraph.prebuilt import create_react_agent

load_dotenv()

# ========== 第1步：创建模型 ==========
llm = ChatOpenAI(
    model="doubao-seed-2-0-lite-260215",
    temperature=0,
    api_key=os.getenv("OPENAI_API_KEY"),
    base_url=os.getenv("OPENAI_BASE_URL"),
)

# ========== 第2步：定义工具（用装饰器，超简单） ==========
@tool
def get_weather(city: str) -> str:
    """查询指定城市的当前天气信息，包括温度和天气状况。"""
    weather_data = {
        "北京": "晴，15-25°C",
        "上海": "多云，18-22°C",
        "深圳": "阵雨，22-30°C",
    }
    return weather_data.get(city, f"暂无 {city} 的天气数据")

@tool
def calculate(expression: str) -> str:
    """进行数学计算，支持加减乘除。输入数学表达式，返回计算结果。"""
    try:
        return str(eval(expression))
    except Exception as e:
        return f"计算出错: {e}"

@tool
def get_current_time() -> str:
    """获取当前的日期和时间。"""
    from datetime import datetime
    now = datetime.now()
    return f"{now.strftime('%Y年%m月%d日 %H:%M:%S')} {['周一','周二','周三','周四','周五','周六','周日'][now.weekday()]}"

# ========== 第3步：创建 Agent（一行代码！） ==========
agent = create_react_agent(
    model=llm,
    tools=[get_weather, calculate, get_current_time],
    prompt="你是一个有用的助手，可以查天气、做计算、看时间。回答简洁友好。",
)

# ========== 第4步：运行 ==========
if __name__ == "__main__":
    # 简单调用
    result = agent.invoke(
        {"messages": [{"role": "user", "content": "北京天气怎么样？适合跑步吗？"}]}
    )
    
    # 打印最终回复
    print(result["messages"][-1].content)
