"""
MCP Client 示例：连接到 MCP Server 并调用工具
"""
import asyncio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def main():
    # 定义 Server 的启动参数
    server_params = StdioServerParameters(
        command="python",
        args=["20_mcp_server.py"],
    )
    
    # 连接到 MCP Server
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            # 初始化连接
            await session.initialize()
            
            # 列出可用工具
            tools = await session.list_tools()
            print("可用工具：")
            for tool in tools.tools:
                print(f"  - {tool.name}: {tool.description}")
            
            # 调用创建笔记工具
            result = await session.call_tool(
                "create_note",
                arguments={
                    "title": "MCP 学习笔记",
                    "content": "今天学了 MCP 协议，理解了 Client-Server 架构",
                    "tags": "MCP,学习",
                }
            )
            print(f"\n创建笔记结果: {result.content[0].text}")
            
            # 调用列表工具
            result = await session.call_tool("list_notes", arguments={})
            print(f"\n笔记列表:\n{result.content[0].text}")

if __name__ == "__main__":
    asyncio.run(main())
