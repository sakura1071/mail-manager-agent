import os
from typing import TypedDict, Literal
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langgraph.graph import StateGraph, START, END

load_dotenv()

llm = ChatOpenAI(
    model="doubao-seed-2-0-lite-260215",
    temperature=0.3,
    api_key=os.getenv("OPENAI_API_KEY"),
    base_url=os.getenv("OPENAI_BASE_URL"),
)

# ========== 定义状态 ==========
class TeamState(TypedDict):
    topic: str              # 研究主题
    research_data: str      # 调研数据
    analysis: str           # 分析结果
    report: str             # 最终报告
    review_feedback: str    # 审核反馈
    is_approved: bool       # 是否通过审核
    revision_count: int     # 修改次数

# ========== 定义各 Agent ==========

def researcher_agent(state: TeamState) -> dict:
    """调研员 Agent：负责搜集和整理信息"""
    print("\n🔍 【调研员】正在搜集信息...")
    
    response = llm.invoke(
        f"""你是一位资深行业调研员。
请针对以下主题，搜集和整理关键信息：

主题：{state['topic']}

请提供：
1. 行业概况（2-3句话）
2. 3-5 个关键数据点（可以是市场规模、增长率、主要参与者等）
3. 2-3 个当前趋势
4. 2-3 个主要挑战

用要点格式输出，每点一行。"""
    )
    print(f"  ✅ 调研完成")
    return {"research_data": response.content}

def analyst_agent(state: TeamState) -> dict:
    """分析师 Agent：负责数据分析和洞察"""
    print("\n📊 【分析师】正在分析数据...")
    
    response = llm.invoke(
        f"""你是一位数据分析师。
基于调研员提供的数据，进行深度分析：

调研数据：
{state['research_data']}

请提供：
1. 关键趋势分析（这些数据说明了什么）
2. 机会点（市场中的机会在哪里）
3. 风险提醒（需要注意的风险）
4. 量化预测（基于趋势做简单预测）

用分析报告的语言风格输出。"""
    )
    print(f"  ✅ 分析完成")
    return {"analysis": response.content}

def writer_agent(state: TeamState) -> dict:
    """撰写 Agent：负责生成报告"""
    print("\n✍️ 【撰写员】正在撰写报告...")
    
    # 如果有修改意见，加入 prompt
    feedback_hint = ""
    if state.get("review_feedback"):
        feedback_hint = f"\n\n请特别注意以下修改意见：\n{state['review_feedback']}"
    
    response = llm.invoke(
        f"""你是一位专业报告撰写专家。
请基于以下材料，撰写一份简洁的行业研究报告：

主题：{state['topic']}

调研数据：
{state['research_data']}

分析结论：
{state['analysis']}
{feedback_hint}

报告格式要求：
1. 标题
2. 摘要（3句话以内）
3. 行业概况
4. 趋势分析
5. 机会与挑战
6. 结论与建议

控制在 500 字以内，语言专业简洁。"""
    )
    print(f"  ✅ 撰写完成")
    return {"report": response.content}

def reviewer_agent(state: TeamState) -> dict:
    """审核 Agent：负责质量把关"""
    print("\n🔎 【审核员】正在审核报告...")
    
    response = llm.invoke(
        f"""你是一位严格的报告审核员。
请审核以下报告的质量：

{state['report']}

请评估：
1. 内容完整性（1-10分）
2. 逻辑连贯性（1-10分）
3. 数据准确性（1-10分）
4. 总体评分（1-10分）

如果总体评分 >= 7 分，输出 "APPROVED"。
如果总体评分 < 7 分，输出 "NEEDS_REVISION" 并给出具体修改建议。

格式：
评分：X/10
状态：APPROVED 或 NEEDS_REVISION
修改建议：（如果需要修改的话）"""
    )
    
    content = response.content
    is_approved = "APPROVED" in content and "NEEDS_REVISION" not in content
    revision_count = state.get("revision_count", 0) + 1
    
    # 最多修改 2 次，避免无限循环
    if revision_count >= 3:
        is_approved = True
        print(f"  ⚠️ 已达最大修改次数，强制通过")
    
    print(f"  {'✅ 通过' if is_approved else '📝 需要修改'}")
    
    return {
        "review_feedback": content,
        "is_approved": is_approved,
        "revision_count": revision_count,
    }

def supervisor_route(state: TeamState) -> str:
    """主管决策：审核通过则结束，否则返回修改"""
    if state.get("is_approved", False):
        return "end"
    else:
        return "revise"

# ========== 构建图 ==========

graph = StateGraph(TeamState)

# 添加节点
graph.add_node("researcher", researcher_agent)
graph.add_node("analyst", analyst_agent)
graph.add_node("writer", writer_agent)
graph.add_node("reviewer", reviewer_agent)

# 定义流程
graph.add_edge(START, "researcher")        # 开始 → 调研
graph.add_edge("researcher", "analyst")    # 调研 → 分析
graph.add_edge("analyst", "writer")        # 分析 → 撰写
graph.add_edge("writer", "reviewer")       # 撰写 → 审核

# 审核后的条件分支
graph.add_conditional_edges(
    "reviewer",
    supervisor_route,
    {"end": END, "revise": "writer"},       # 通过则结束，否则回到撰写
)

# 编译
team = graph.compile()

# ========== 运行 ==========

if __name__ == "__main__":
    print("=" * 60)
    print("  AI 研报团队 🤖🤖🤖🤖")
    print("=" * 60)
    
    result = team.invoke({
        "topic": "2025年大模型与AI Agent行业发展",
        "revision_count": 0,
    })
    
    print("\n" + "=" * 60)
    print("📄 最终报告")
    print("=" * 60)
    print(result["report"])
    
    print(f"\n📋 审核反馈：")
    print(result["review_feedback"])
    print(f"\n🔄 修改次数：{result['revision_count']}")
