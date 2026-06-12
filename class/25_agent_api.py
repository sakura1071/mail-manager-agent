"""
用 FastAPI 将 Agent 封装为 REST API
"""
import os
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from langchain_openai import ChatOpenAI
from langchain_core.tools import tool
from langgraph.prebuilt import create_react_agent
from langgraph.checkpoint.memory import MemorySaver

load_dotenv()

# ========== 初始化 Agent ==========

llm = ChatOpenAI(
    model="doubao-seed-2-0-lite-260215", # 替换自己的模型
    temperature=0,
    api_key=os.getenv("OPENAI_API_KEY"),
    base_url=os.getenv("OPENAI_BASE_URL"),
)

@tool
def search_knowledge(query: str) -> str:
    """搜索知识库获取信息。"""
    # 简化版，实际接入向量数据库
    return f"知识库搜索结果：关于 '{query}' 的相关信息..."

@tool
def calculate(expression: str) -> str:
    """数学计算。"""
    try:
        return str(eval(expression))
    except:
        return "计算出错"

memory = MemorySaver()
agent = create_react_agent(
    model=llm,
    tools=[search_knowledge, calculate],
    prompt="你是一个智能助手，可以搜索知识库和进行计算。回答简洁准确。",
    checkpointer=memory,
)

# ========== FastAPI 应用 ==========

app = FastAPI(title="Agent API", version="1.0")

class ChatRequest(BaseModel):
    message: str
    session_id: str = "default"

class ChatResponse(BaseModel):
    reply: str
    session_id: str

@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """与 Agent 对话"""
    try:
        result = agent.invoke(
            {"messages": [{"role": "user", "content": request.message}]},
            config={"configurable": {"thread_id": request.session_id}},
        )
        reply = result["messages"][-1].content
        return ChatResponse(reply=reply, session_id=request.session_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/health")
async def health():
    """健康检查接口"""
    return {"status": "ok"}

# 启动命令：uvicorn 25_agent_api:app --host 0.0.0.0 --port 8000 --reload
