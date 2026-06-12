# 01_hello_llm.py
import os
from dotenv import load_dotenv
from openai import OpenAI

# 加载环境变量
load_dotenv()

# 创建客户端
client = OpenAI(
    api_key=os.getenv("OPENAI_API_KEY"),
    base_url=os.getenv("OPENAI_BASE_URL"),
)

# 发送请求
response = client.chat.completions.create(
    model="doubao-seed-2-0-lite-260215",  # 或你使用的模型名称
    messages=[
        {"role": "system", "content": "你是一个友好的AI助手。"},
        {"role": "user", "content": "用一句话解释什么是AI Agent。"},
    ],
    temperature=0.7,
)

# 打印回复
print(response.choices[0].message.content)
