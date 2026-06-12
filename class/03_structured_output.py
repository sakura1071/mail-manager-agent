import os
import json
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()
client = OpenAI(
    api_key=os.getenv("OPENAI_API_KEY"),
    base_url=os.getenv("OPENAI_BASE_URL"),
)

SYSTEM_PROMPT = """你是一个信息提取助手。
用户会给你一段文本，你需要从中提取结构化信息。

请严格按照以下 JSON 格式输出，不要输出任何其他内容：
{
    "people": ["提到的人名列表"],
    "locations": ["提到的地点列表"],
    "dates": ["提到的日期列表"],
    "summary": "一句话摘要"
}
"""

def extract_info(text: str) -> dict:
    """从文本中提取结构化信息"""
    response = client.chat.completions.create(
        model="doubao-seed-2-0-lite-260215", # 或你使用的模型名称
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": text},
        ],
        temperature=0,  # 设为 0，让输出更稳定
    )
    
    result_text = response.choices[0].message.content
    
    # 尝试解析 JSON
    try:
        return json.loads(result_text)
    except json.JSONDecodeError:
        # 如果解析失败，尝试提取 JSON 部分
        import re
        json_match = re.search(r'\{.*\}', result_text, re.DOTALL)
        if json_match:
            return json.loads(json_match.group())
        return {"error": "解析失败", "raw": result_text}

# 测试
text = """
2024年3月15日，张三和李四在北京参加了人工智能大会。
会议期间，他们与来自上海的王五讨论了大模型的最新进展。
会后，团队计划于4月1日在深圳举办一场技术研讨会。
"""

result = extract_info(text)
print(json.dumps(result, ensure_ascii=False, indent=2))
