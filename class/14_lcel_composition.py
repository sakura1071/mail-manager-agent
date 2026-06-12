import os
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnablePassthrough, RunnableLambda

load_dotenv()

llm = ChatOpenAI(
    model="doubao-seed-2-0-lite-260215",
    temperature=0,
    api_key=os.getenv("OPENAI_API_KEY"),
    base_url=os.getenv("OPENAI_BASE_URL"),
)

# ========== 示例1：链的串联（顺序执行） ==========

# 第一步：生成文章大纲
outline_prompt = ChatPromptTemplate.from_template(
    "请为主题「{topic}」生成一个 3 点文章大纲，每点一行。"
)

# 第二步：根据大纲写文章
article_prompt = ChatPromptTemplate.from_template(
    "请根据以下大纲，写一篇 200 字的短文：\n\n{outline}"
)

# 串联两步
outline_chain = outline_prompt | llm | StrOutputParser()
article_chain = (
    {"outline": outline_chain}  # 第一步的输出作为第二步的输入
    | article_prompt
    | llm
    | StrOutputParser()
)

result = article_chain.invoke({"topic": "AI Agent 的未来"})
print("=== 生成的文章 ===")
print(result)

# ========== 示例2：并行执行 ==========

from langchain_core.runnables import RunnableParallel

# 同时生成中文和英文摘要
cn_prompt = ChatPromptTemplate.from_template("用中文一句话总结：{text}")
en_prompt = ChatPromptTemplate.from_template("Summarize in one English sentence: {text}")

parallel_chain = RunnableParallel(
    chinese=cn_prompt | llm | StrOutputParser(),
    english=en_prompt | llm | StrOutputParser(),
)

text = "LangChain是一个用于构建大语言模型应用的开源框架，提供了工具调用、记忆管理、检索增强等核心能力。"
result = parallel_chain.invoke({"text": text})
print(f"\n中文摘要: {result['chinese']}")
print(f"英文摘要: {result['english']}")

# ========== 示例3：条件路由 ==========

from langchain_core.runnables import RunnableBranch

# 根据输入长度选择不同的处理方式
short_prompt = ChatPromptTemplate.from_template("请直接回答这个问题：{input}")
long_prompt = ChatPromptTemplate.from_template("这是一个复杂问题，请分步骤详细回答：{input}")

branch_chain = RunnableBranch(
    (lambda x: len(x["input"]) > 50, long_prompt | llm | StrOutputParser()),
    short_prompt | llm | StrOutputParser(),
)

print("\n短问题:", branch_chain.invoke({"input": "Python是什么？"}))
print("\n长问题:", branch_chain.invoke({"input": "请解释Python中装饰器的工作原理，包括闭包的概念，以及常见的使用场景和最佳实践，最好能给出一些实际开发中的例子"}))
