# 02_multi_turn_chat.py
import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()
client = OpenAI(
    api_key=os.getenv("OPENAI_API_KEY"),
    base_url=os.getenv("OPENAI_BASE_URL"),
)

def chat():
    """一个简单的多轮对话程序"""
    # 对话历史列表 —— 这就是最简单的"记忆"
    messages = [
        {"role": "system", "content": "你是一个博学的计算机视觉工程师，擅长解决各类视觉领域下游任务。"}
    ]
    
    print("=" * 50)
    print("  多轮对话程序（输入 quit 退出）")
    print("=" * 50)
    
    while True:
        # 获取用户输入
        user_input = input("\n你: ").strip()
        if user_input.lower() in ["quit", "exit", "q"]:
            print("再见！")
            break
        
        # 把用户消息加入历史
        messages.append({"role": "user", "content": user_input})
        
        # 调用 API
        response = client.chat.completions.create(
            model="doubao-seed-2-0-lite-260215", # 使用自己的模型
            messages=messages,
            temperature=0.7,
        )
        
        # 获取回复
        assistant_message = response.choices[0].message.content
        
        # 把助手回复也加入历史（这样下一轮对话就能记住之前说的话）
        messages.append({"role": "assistant", "content": assistant_message})
        
        print(f"\nAI: {assistant_message}")

if __name__ == "__main__":
    chat()
