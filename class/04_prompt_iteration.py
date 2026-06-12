import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()
client = OpenAI(
    api_key=os.getenv("OPENAI_API_KEY"),
    base_url=os.getenv("OPENAI_BASE_URL"),
)

def test_prompt(system_prompt: str, test_cases: list[str]):
    """批量测试一个 System Prompt 的效果"""
    print(f"\n{'=' * 60}")
    print(f"System Prompt: {system_prompt[:80]}...")
    print('=' * 60)
    
    for i, user_input in enumerate(test_cases, 1):
        response = client.chat.completions.create(
            model="doubao-seed-2-0-lite-260215", # 改成自己的模型
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_input},
            ],
            temperature=0,
        )
        print(f"\n--- 测试 {i} ---")
        print(f"输入: {user_input}")
        print(f"输出: {response.choices[0].message.content}")

# 测试用例
test_cases = [
    """class Solution:
    def setZeroes(self, matrix: List[List[int]]) -> None:
        line = [True for i in range(0,len(matrix))]
        row = [True for i in range(0,len(matrix[0]))]
        for i in range(0, len(matrix)):
            for j in range(0, len(matrix[0])):
                if matrix[i][j] == 0:
                    line[i] = False
                    row[j] = False
        for i in range(0, len(matrix)):
            if not line[i]:
                for j in range(0, len(matrix[0])):
                    matrix[i][j] = 0
        for j in range(0, len(matrix[0])):
            if not row[j]:
                for i in range(0, len(matrix)):
                    matrix[i][j] = 0
""",
    "1+1等于几？",  # 超出范围的请求
]

# V1 版本：简单的 Prompt
prompt_v1 = "你是一个邮件写作助手。"

# V2 版本：加上格式和边界
prompt_v2 = """你是一个专业的python代码审查助手。你可以改进用户输入的代码，给出改进建议及改进后的整个代码

## 职责
- 帮助用户debug用户输入的代码，并给出改进建议
- 只处理改进python代码的请求
- 对于非python代码相关的请求，礼貌拒绝并说明你只能帮助改进代码

## 输出格式
回复格式如下：
---
审查结果：<给出代码中可以改进的部分及语法存在的错误>
改进代码：<经改进后的代码输出，格式严格按照代码语法要求>
---
"""

# 对比两个版本
test_prompt(prompt_v2, test_cases)
