import json
import os
from datetime import datetime

class LongTermMemory:
    """简单的长期记忆实现（基于 JSON 文件）"""
    
    def __init__(self, filepath: str = "memory.json"):
        self.filepath = filepath
        self.memories = self._load()
    
    def _load(self) -> dict:
        """加载记忆文件"""
        default_data = {"user_profile": {}, "facts": [], "preferences": []}
        if os.path.exists(self.filepath):
            try:
                with open(self.filepath, "r", encoding="utf-8") as f:
                    return json.load(f)
            except json.JSONDecodeError:
                return default_data
        return default_data
    
    def _save(self):
        """保存到文件"""
        with open(self.filepath, "w", encoding="utf-8") as f:
            json.dump(self.memories, f, ensure_ascii=False, indent=2)
    
    def save_fact(self, fact: str, category: str = "general"):
        """保存一条事实"""
        self.memories["facts"].append({
            "content": fact,
            "category": category,
            "timestamp": datetime.now().isoformat(),
        })
        self._save()
    
    def save_preference(self, key: str, value: str):
        """保存用户偏好"""
        self.memories["preferences"].append({
            "key": key,
            "value": value,
            "timestamp": datetime.now().isoformat(),
        })
        self._save()
    
    def update_profile(self, key: str, value: str):
        """更新用户画像"""
        self.memories["user_profile"][key] = value
        self._save()
    
    def search(self, query: str) -> list:
        """简单的关键词搜索"""
        results = []
        query_lower = query.lower()
        
        for fact in self.memories["facts"]:
            if query_lower in fact["content"].lower():
                results.append(fact)
        
        for pref in self.memories["preferences"]:
            if query_lower in pref["key"].lower() or query_lower in pref["value"].lower():
                results.append(pref)
        
        return results
    
    def get_profile_summary(self) -> str:
        """获取用户画像摘要"""
        profile = self.memories["user_profile"]
        if not profile:
            return "暂无用户画像信息。"
        return "\n".join(f"- {k}: {v}" for k, v in profile.items())

# ========== 使用示例 ==========

memory = LongTermMemory("./user_memory.json")

# 保存信息
memory.update_profile("name", "小明")
memory.update_profile("role", "后端工程师")
memory.save_preference("编程语言", "喜欢用 Python")
memory.save_preference("回答风格", "喜欢简洁的回答，带代码示例")
memory.save_fact("小明负责用户中心项目", "work")
memory.save_fact("团队用 FastAPI 做后端", "tech")

# 搜索
results = memory.search("Python")
print("搜索 'Python' 的结果:", results)

# 获取用户画像
print("\n用户画像:")
print(memory.get_profile_summary())
