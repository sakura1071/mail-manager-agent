from langchain_core.tools import tool
from pydantic import BaseModel, Field

# 方式一：简单工具，用 @tool 装饰器
@tool
def search_web(query: str) -> str:
    """在互联网上搜索信息。当你需要查找最新资讯、事实性问题时使用。"""
    # 模拟搜索结果
    return f"搜索 '{query}' 的结果：这是一些模拟的搜索结果..."

# 方式二：需要多个参数时，用 Pydantic 定义输入结构
class TranslateInput(BaseModel):
    text: str = Field(description="要翻译的文本")
    target_lang: str = Field(description="目标语言，如：English, Japanese, French")

@tool(args_schema=TranslateInput)
def translate(text: str, target_lang: str) -> str:
    """将文本翻译成指定的目标语言。"""
    # 实际项目中调用翻译 API
    return f"[翻译成{target_lang}] {text}"

# 方式三：需要复杂逻辑的工具
@tool
def read_file(filepath: str) -> str:
    """读取指定路径的文件内容。只能读取 .txt 和 .md 文件。"""
    if not filepath.endswith(('.txt', '.md')):
        return "错误：只支持读取 .txt 和 .md 文件"
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
        # 如果文件太长，只返回前 1000 个字符
        if len(content) > 1000:
            return content[:1000] + "\n...(文件内容过长，已截断)"
        return content
    except FileNotFoundError:
        return f"错误：文件 {filepath} 不存在"
