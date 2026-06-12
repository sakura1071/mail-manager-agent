import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()
client = OpenAI(
    api_key=os.getenv("OPENAI_API_KEY"),
    base_url=os.getenv("OPENAI_BASE_URL"),
)

def summarize_conversation(messages: list) -> str:
    """用 LLM 总结对话历史"""
    # 把对话历史格式化为文本
    conversation_text = ""
    for m in messages:
        if m["role"] == "user":
            conversation_text += f"用户: {m['content']}\n"
        elif m["role"] == "assistant":
            conversation_text += f"助手: {m['content']}\n"
    
    response = client.chat.completions.create(
        model="doubao-seed-2-0-lite-260215",
        messages=[{
            "role": "user",
            "content": f"""请用 2-3 句话总结以下对话的要点，保留关键信息：

{conversation_text}

总结："""
        }],
        temperature=0,
    )
    return response.choices[0].message.content

def smart_memory(messages: list, max_recent: int = 6, summary_threshold: int = 20) -> list:
    """智能记忆管理：历史对话压缩为摘要 + 保留最近几轮"""
    system_msgs = [m for m in messages if m["role"] == "system"]
    other_msgs = [m for m in messages if m["role"] != "system"]
    
    if len(other_msgs) <= max_recent:
        return messages  # 对话不长，不需要压缩
    
    # 把较早的对话压缩为摘要
    old_msgs = other_msgs[:-max_recent]
    recent_msgs = other_msgs[-max_recent:]
    
    summary = summarize_conversation(old_msgs)
    
    # 构建新的消息列表：system + 摘要 + 最近对话
    summary_msg = {"role": "system", "content": f"之前的对话摘要：{summary}"}
    
    return system_msgs + [summary_msg] + recent_msgs

def print_messages(title: str, messages: list) -> None:
    """打印消息列表，方便观察压缩前后的差异"""
    print(f"\n=== {title} ===")
    for i, msg in enumerate(messages, start=1):
        print(f"{i:02d}. {msg['role']}: {msg['content']}")

def demo_smart_memory() -> None:
    """演示 smart_memory 的效果"""
    demo_messages = [
        {"role": "system", "content": "你是一个耐心的 Python 助手。"},
        {"role": "user", "content": "我想学 Python，应该先学什么？"},
        {"role": "assistant", "content": "建议先从变量、条件判断、循环和函数开始。"},
        {"role": "user", "content": "变量和列表有什么区别？"},
        {"role": "assistant", "content": "变量是名字，列表是一种可以存多个值的数据结构。"},
        {"role": "user", "content": "那 for 循环一般怎么用？"},
        {"role": "assistant", "content": "可以用 for 遍历列表，比如依次处理每个元素。"},
        {"role": "user", "content": "函数参数和返回值我总是容易混。"},
        {"role": "assistant", "content": "参数是输入，返回值是输出，可以把函数理解成一个加工厂。"},
        {"role": "user", "content": "能不能最后再给我一个学习顺序？"},
        {"role": "assistant", "content": "可以，最后我会给你一个从基础到实战的学习路线。"},
    ]

    print_messages("压缩前", demo_messages)

    original_summarize = summarize_conversation

    try:
        compressed_messages = smart_memory(demo_messages, max_recent=4)
    finally:
        globals()["summarize_conversation"] = original_summarize

    print_messages("压缩后", compressed_messages)

if __name__ == "__main__":
    demo_smart_memory()
