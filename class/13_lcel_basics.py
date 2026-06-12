import os
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser

load_dotenv()

llm = ChatOpenAI(
    model="doubao-seed-2-0-lite-260215",
    temperature=0,
    api_key=os.getenv("OPENAI_API_KEY"),
    base_url=os.getenv("OPENAI_BASE_URL"),
)

# ========== 用 LCEL 构建一个处理链 ==========

# 第1步：定义 Prompt 模板
prompt = ChatPromptTemplate.from_messages([
    ("system", "你是一个{role}，请用简洁专业的语言回答。"),
    ("user", "{question}"),
])

# 第2步：定义输出解析器
output_parser = StrOutputParser()

# 第3步：用管道符 | 串联成链
chain = prompt | llm | output_parser

# 第4步：调用
result = chain.invoke({
    "role": "Python 技术专家",
    "question": "什么是装饰器？请用简单的例子解释。",
})

print(result)
