"""
支持流式输出的 Agent API（打字机效果）
"""
import os
import json
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse
from langchain_openai import ChatOpenAI
from langchain_core.tools import tool
from langgraph.prebuilt import create_react_agent as create_agent
from langgraph.checkpoint.memory import MemorySaver

load_dotenv()

llm = ChatOpenAI(
    model="doubao-seed-2-0-lite-260215", # 替换为自己的模型
    temperature=0,
    api_key=os.getenv("OPENAI_API_KEY"),
    base_url=os.getenv("OPENAI_BASE_URL"),
    streaming=True,
)

@tool
def search_knowledge(query: str) -> str:
    """搜索知识库。"""
    return f"关于 '{query}' 的搜索结果..."

memory = MemorySaver()

agent = create_agent(
    model=llm,
    tools=[search_knowledge],
    prompt="你是一个智能助手。",
    checkpointer=memory,
)
# ==========================================

app = FastAPI(title="Agent Streaming API")

# 允许前端跨域访问
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

class ChatRequest(BaseModel):
    message: str
    session_id: str = "default"

@app.post("/chat/stream")
async def chat_stream(request: ChatRequest):
    """流式输出接口（SSE）- 使用 LangChain 标准 astream_events"""
    
    async def event_generator():
        try:
            # LangChain 官方标准的流式事件监听用法
            async for event in agent.astream_events(
                {"messages": [{"role": "user", "content": request.message}]},
                config={"configurable": {"thread_id": request.session_id}},
                version="v2",
            ):
                kind = event["event"]
                
                # 标准流式吐字事件 (如果底层大模型正确触发了 Token 流)
                if kind == "on_chat_model_stream":
                    content = event["data"]["chunk"].content
                    if content:
                        yield {
                            "event": "message",
                            "data": json.dumps({"type": "token", "content": content}, ensure_ascii=False),
                        }
                        
                
                # 标准工具调用开始事件
                elif kind == "on_tool_start":
                    tool_name = event["name"]
                    yield {
                        "event": "message",
                        "data": json.dumps({"type": "tool_call", "tool": tool_name}, ensure_ascii=False),
                    }
            
            # 发送结束标记
            yield {
                "event": "message",
                "data": json.dumps({"type": "done"}, ensure_ascii=False),
            }
            
        except Exception as e:
            yield {
                "event": "error",
                "data": json.dumps({"error": str(e)}, ensure_ascii=False),
            }
    
    return EventSourceResponse(event_generator())

# 启动命令：uvicorn 26_agent_api_streaming:app --host 0.0.0.0 --port 8000
