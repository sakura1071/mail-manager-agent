import os
import json
import requests
import concurrent.futures
from datetime import datetime
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()
client = OpenAI(
    api_key=os.getenv("OPENAI_API_KEY"),
    base_url=os.getenv("OPENAI_BASE_URL"),
)

# ========== 第1步：定义工具的实际功能 ==========

def _get_city_coordinates(city: str) -> tuple:
    """通过城市名获取经纬度坐标"""
    geocoding_url = "https://geocoding-api.open-meteo.com/v1/search"
    params = {"name": city, "count": 1, "language": "zh"}
    try:
        response = requests.get(geocoding_url, params=params, timeout=10)
        if response.status_code == 200:
            data = response.json()
            if data.get("results"):
                result = data["results"][0]
                return result["latitude"], result["longitude"]
    except Exception:
        pass
    return None, None

def _weather_code_to_desc(code: int) -> str:
    """将WMO天气代码转换为中文描述"""
    weather_codes = {
        0: "晴", 1: "晴", 2: "少云", 3: "多云",
        45: "雾", 48: "雾凇",
        51: "小雨", 53: "小雨", 55: "中雨",
        56: "冻雨", 57: "冻雨",
        61: "小雨", 63: "中雨", 65: "大雨",
        66: "冻雨", 67: "冻雨",
        71: "小雪", 73: "中雪", 75: "大雪",
        77: "雪粒",
        80: "阵雨", 81: "阵雨", 82: "暴雨",
        85: "阵雪", 86: "阵雪",
        95: "雷暴", 96: "雷暴伴冰雹", 99: "雷暴伴冰雹",
    }
    return weather_codes.get(code, "未知")

def get_weather(city: str) -> str:
    """查询指定城市的当前天气（使用Open-Meteo API）"""
    lat, lon = _get_city_coordinates(city)
    if lat is None or lon is None:
        return json.dumps({"city": city, "error": "未找到该城市"}, ensure_ascii=False)
    
    weather_url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": ["temperature_2m", "relative_humidity_2m", "weather_code"],
        "timezone": "auto",
    }
    
    try:
        response = requests.get(weather_url, params=params, timeout=10)
        if response.status_code == 200:
            data = response.json()
            current = data.get("current", {})
            temp = current.get("temperature_2m", "未知")
            humidity = current.get("relative_humidity_2m", "未知")
            weather_code = current.get("weather_code", 0)
            weather_desc = _weather_code_to_desc(weather_code)
            return json.dumps({
                "city": city,
                "temp": f"{temp}°C",
                "weather": weather_desc,
                "humidity": f"{humidity}%",
            }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"city": city, "error": str(e)}, ensure_ascii=False)
    
    return json.dumps({"city": city, "error": "获取天气失败"}, ensure_ascii=False)

def get_current_time() -> str:
    """获取当前时间"""
    now = datetime.now()
    return json.dumps({
        "date": now.strftime("%Y年%m月%d日"),
        "time": now.strftime("%H:%M:%S"),
        "weekday": ["周一","周二","周三","周四","周五","周六","周日"][now.weekday()],
    }, ensure_ascii=False)

def calculate(expression: str) -> str:
    """安全的数学计算"""
    try:
        # 只允许基本数学运算
        allowed_chars = set("0123456789+-*/().% ")
        if all(c in allowed_chars for c in expression):
            result = eval(expression)
            return json.dumps({"expression": expression, "result": result}, ensure_ascii=False)
        else:
            return json.dumps({"error": "不支持的表达式"}, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": str(e)}, ensure_ascii=False)

# ========== 第2步：定义工具描述（给 LLM 看的） ==========

tools = [
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "查询指定城市的当前天气，包括温度、天气状况和湿度",
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {"type": "string", "description": "城市名称，如：北京、上海、深圳"},
                },
                "required": ["city"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_current_time",
            "description": "获取当前的日期和时间",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculate",
            "description": "进行数学计算，支持加减乘除和括号",
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {"type": "string", "description": "数学表达式，如：(1+2)*3"},
                },
                "required": ["expression"],
            },
        },
    },
]

# 工具名称到函数的映射
tool_functions = {
    "get_weather": get_weather,
    "get_current_time": get_current_time,
    "calculate": calculate,
}

# ========== 第3步：实现 Agent 主循环 ==========

def run_agent(user_input: str):
    """运行一个带工具调用的 Agent"""
    print(f"\n🧑 用户: {user_input}")
    
    messages = [
        {"role": "system", "content": "你是一个有用的助手，可以查天气、看时间、做计算。回答要简洁友好。"},
        {"role": "user", "content": user_input},
    ]
    
    # 第一次调用 LLM
    response = client.chat.completions.create(
        model="doubao-seed-2-0-lite-260215",
        messages=messages,
        tools=tools,
    )
    
    message = response.choices[0].message
    
    # 检查是否需要调用工具
    while message.tool_calls:
        print(f"🤖 Agent 决定调用工具...")
        
        # 把 LLM 的回复（包含 tool_calls）加入消息历史
        messages.append(message)
        
        # 并发执行工具调用
        with concurrent.futures.ThreadPoolExecutor() as executor:
            future_to_tool = []
            
            for tool_call in message.tool_calls:
                func_name = tool_call.function.name
                try:
                    func_args = json.loads(tool_call.function.arguments)
                except json.JSONDecodeError:
                    func_args = {}
                
                print(f"   🔧 提交并发调用: {func_name}({func_args})")
                
                # 提交给线程池执行
                func = tool_functions[func_name]
                future = executor.submit(func, **func_args)
                future_to_tool.append((tool_call, future))
            
            # 按序收集结果并告诉 LLM
            for tool_call, future in future_to_tool:
                try:
                    result = future.result()
                except Exception as e:
                    result = str(e)
                    
                print(f"   📋 结果: {result}")
                
                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": result,
                })
        
        # 再次调用 LLM，让它根据工具结果生成最终回复
        response = client.chat.completions.create(
            model="doubao-seed-2-0-lite-260215",
            messages=messages,
            tools=tools,
        )
        message = response.choices[0].message
    
    print(f"🤖 Agent: {message.content}")
    return message.content

# ========== 测试 ==========

if __name__ == "__main__":
    # 测试1：需要查天气
    run_agent("深圳今天天气怎么样？")
    
    # 测试2：需要看时间
    run_agent("现在几点了？今天星期几？")
    
    # 测试3：需要计算
    run_agent("帮我算一下，如果一个月工资 15000，扣除 22% 的税和社保，实际到手多少？")
    
    # 测试4：不需要工具
    run_agent("给我讲个笑话吧")
    
    # 测试5：需要多个工具
    run_agent("现在几点了？北京天气怎么样？适不适合出门？")
