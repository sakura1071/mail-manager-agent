"""
基于 Chroma 向量库 + 轻量知识图谱的混合长期记忆 —— 关键设计点说明
==================================================================

本文件在 17_long_term_memory_chroma.py 的基础上，补充“知识图谱（KG）”层，
解决向量检索“擅长语义相似、却无法表达实体间关系”的天然短板。

—— 与上一版相比的扩展 ——

设计点 6) 向量 ⊕ 知识图谱：互补而非替代
   - 向量索引擅长 “模糊语义” —— 例如搜 "Python" 能召回 "团队用 FastAPI 做后端"；
     但无法表达 “小明 —负责→ 用户中心项目 —使用→ FastAPI” 这种实体—关系结构。
   - 知识图谱以三元组 (subject, predicate, object) 显式建模 “关系”，
     天然支持 “某项目用了什么技术？” “小明负责的项目使用了哪些框架？”
     这种多跳、反向、结构化查询。
   - 两者协同的典型用法：
       1. 向量检索负责 “找入口”（在自然语言查询里找出最相关的语料/实体）；
       2. 知识图谱负责 “沿关系扩展”（从入口实体出发，沿谓语跳 N 步，得到结构化上下文）。

设计点 7) 三元组双写：一次写入，两边可查
   - add_relation(s, p, o) 会同时：
       a. 在 KG 里写入结构化三元组（保留关系语义）；
       b. 把 “s p o” 转成自然语言句子 add 到 Chroma 的 facts collection
          （让向量检索也能命中该事实）。
   - 这样无论用户用 “Python” 这种语义查询，还是 “小明负责什么” 这种关系查询，
     都能从同一份记忆里得到答案。

设计点 8) 零新增依赖的轻量 KG 实现
   - 不引入 networkx / Neo4j：用 dict + JSON 持久化即可表达
     {entities, relations}；BFS 实现多跳路径搜索。
   - 与 Chroma 持久化目录分离（./chroma_memory_kg + kg_memory.json），
     便于单独备份、清理。

—— 沿用上一版的设计点（精简提示，详见 17_long_term_memory_chroma.py 文件头） ——

设计点 1) 三个 Collection 各司其职：user_profile / facts / preferences
设计点 2) Embedding 复用项目约定：OpenAIEmbeddingFunction + doubao-embedding-vision
设计点 3) upsert（覆盖画像）vs add（流式累计事实/偏好）
设计点 4) search 从子串匹配升级为向量语义检索
设计点 5) 持久化目录隔离（默认 ./chroma_memory_kg）
"""
import os
import json
import uuid
from collections import deque
from datetime import datetime
from typing import Optional
from dotenv import load_dotenv

import chromadb
from chromadb.utils import embedding_functions

load_dotenv()


# ============================================================
# 一、轻量知识图谱（纯 Python dict + JSON 持久化）
# ============================================================
class KnowledgeGraph:
    """轻量级知识图谱：三元组 (subject, predicate, object) + 实体属性。"""

    def __init__(self, filepath: str = "kg_memory.json"):
        self.filepath = filepath
        self.data = self._load()

    # ---------- 持久化 ----------
    def _load(self) -> dict:
        default = {"entities": {}, "relations": []}
        if os.path.exists(self.filepath):
            try:
                with open(self.filepath, "r", encoding="utf-8") as f:
                    return json.load(f)
            except json.JSONDecodeError:
                return default
        return default

    def _save(self):
        with open(self.filepath, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)

    # ---------- 实体 ----------
    def add_entity(self, name: str, etype: str = "generic", **props):
        """新增/更新实体节点。"""
        # 【设计点 6/8】实体以 name 为主键 upsert，属性合并。
        node = self.data["entities"].get(name, {"type": etype, "props": {}})
        node["type"] = etype or node["type"]
        node["props"].update(props)
        node["props"]["updated_at"] = datetime.now().isoformat()
        self.data["entities"][name] = node
        self._save()

    def get_entity(self, name: str) -> Optional[dict]:
        return self.data["entities"].get(name)

    # ---------- 关系 ----------
    def add_relation(self, subject: str, predicate: str, object_: str, **props):
        """新增三元组关系，并自动补建实体节点。"""
        # 【设计点 6】关系是 KG 的一等公民 —— 显式建模，区别于向量检索。
        if subject not in self.data["entities"]:
            self.add_entity(subject)
        if object_ not in self.data["entities"]:
            self.add_entity(object_)

        triple = {
            "subject": subject,
            "predicate": predicate,
            "object": object_,
            "props": {**props, "timestamp": datetime.now().isoformat()},
        }
        self.data["relations"].append(triple)
        self._save()
        return triple

    def neighbors(self, name: str, predicate: Optional[str] = None,
                  direction: str = "both") -> list:
        """返回与某实体相关的三元组。direction: out / in / both"""
        # 【设计点 6】支持反向查询（“用了 FastAPI 的项目有哪些？” = direction='in'）。
        out = []
        for r in self.data["relations"]:
            if predicate is not None and r["predicate"] != predicate:
                continue
            if direction in ("out", "both") and r["subject"] == name:
                out.append({**r, "_direction": "out"})
            if direction in ("in", "both") and r["object"] == name:
                out.append({**r, "_direction": "in"})
        return out

    def find_path(self, src: str, dst: str, max_hops: int = 3) -> list:
        """BFS 找出 src→dst 之间长度 ≤ max_hops 的所有路径（每条路径是三元组列表）。"""
        # 【设计点 6】多跳路径推理是图谱独有的能力。
        if src not in self.data["entities"] or dst not in self.data["entities"]:
            return []
        paths = []
        queue = deque([(src, [])])
        while queue:
            node, path = queue.popleft()
            if len(path) > max_hops:
                continue
            for triple in self.neighbors(node, direction="both"):
                next_node = triple["object"] if triple["_direction"] == "out" else triple["subject"]
                # 简单防环：跳过已经在路径中出现过的节点
                visited = {p["subject"] for p in path} | {p["object"] for p in path}
                if next_node in visited and next_node != dst:
                    continue
                new_path = path + [triple]
                if next_node == dst:
                    paths.append(new_path)
                elif len(new_path) < max_hops:
                    queue.append((next_node, new_path))
        return paths

    def triples_as_sentences(self) -> list:
        """把所有三元组转成自然语言句子，方便灌入向量库。"""
        # 【设计点 7】三元组双写的“向量侧”：用句子让 embedding 模型有内容可向量化。
        return [
            f"{r['subject']} {r['predicate']} {r['object']}"
            for r in self.data["relations"]
        ]


# ============================================================
# 二、混合长期记忆：Chroma 向量库 ⊕ 知识图谱
# ============================================================
class LongTermMemoryKG:
    """组合 Chroma（语义层）与 KnowledgeGraph（关系层）的长期记忆。"""

    def __init__(self,
                 persist_directory: str = "./chroma_memory_kg",
                 kg_path: str = "kg_memory.json"):
        # 【设计点 2：Embedding 复用项目约定】
        self.embedding_fn = embedding_functions.OpenAIEmbeddingFunction(
            api_key=os.getenv("OPENAI_API_KEY"),
            api_base=os.getenv("OPENAI_BASE_URL"),
            model_name="doubao-embedding-vision",
        )

        # 【设计点 5：持久化目录隔离】 —— 与 17_long_term_memory_chroma.py 的目录分开
        self.client = chromadb.PersistentClient(path=persist_directory)

        # 【设计点 1：三个 Collection 各司其职】
        self.profile_col = self.client.get_or_create_collection(
            name="user_profile", embedding_function=self.embedding_fn,
        )
        self.facts_col = self.client.get_or_create_collection(
            name="facts", embedding_function=self.embedding_fn,
        )
        self.prefs_col = self.client.get_or_create_collection(
            name="preferences", embedding_function=self.embedding_fn,
        )

        # 【设计点 6：补充知识图谱层】
        self.kg = KnowledgeGraph(kg_path)

    # ---------- 与上一版相同的写入 API ----------
    def update_profile(self, key: str, value: str):
        # 【设计点 3a】upsert 覆盖语义
        self.profile_col.upsert(
            ids=[key],
            documents=[f"{key}: {value}"],
            metadatas=[{"key": key, "value": value,
                        "timestamp": datetime.now().isoformat()}],
        )

    def save_fact(self, fact: str, category: str = "general"):
        # 【设计点 3b】add + UUID 流式累计
        self.facts_col.add(
            ids=[str(uuid.uuid4())],
            documents=[fact],
            metadatas=[{"category": category,
                        "timestamp": datetime.now().isoformat()}],
        )

    def save_preference(self, key: str, value: str):
        self.prefs_col.add(
            ids=[str(uuid.uuid4())],
            documents=[f"{key}: {value}"],
            metadatas=[{"key": key, "value": value,
                        "timestamp": datetime.now().isoformat()}],
        )

    # ---------- 知识图谱写入（双写） ----------
    def add_entity(self, name: str, etype: str = "generic", **props):
        """直接代理到 KG。"""
        self.kg.add_entity(name, etype=etype, **props)

    def add_relation(self, subject: str, predicate: str, object_: str, **props):
        """
        【设计点 7：三元组双写】
        1) 写入 KG —— 保留结构化关系语义（支持反向/多跳查询）；
        2) 把 “s p o” 自然语言句子 add 到 Chroma facts collection ——
           让向量检索也能召回该事实（保留模糊语义匹配能力）。
        """
        triple = self.kg.add_relation(subject, predicate, object_, **props)
        sentence = f"{subject} {predicate} {object_}"
        self.facts_col.add(
            ids=[str(uuid.uuid4())],
            documents=[sentence],
            metadatas=[{
                "category": "kg_triple",
                "subject": subject,
                "predicate": predicate,
                "object": object_,
                "timestamp": datetime.now().isoformat(),
            }],
        )
        return triple

    # ---------- 检索 ----------
    def vector_search(self, query: str, k: int = 3) -> list:
        """纯向量检索：跨 facts + preferences 做语义近邻。"""
        # 【设计点 4】子串匹配 -> 向量语义检索
        results = []
        for col, source in [(self.facts_col, "fact"), (self.prefs_col, "preference")]:
            count = col.count()
            if count == 0:
                continue
            n = min(k, count)
            res = col.query(query_texts=[query], n_results=n)
            docs = res.get("documents", [[]])[0]
            metas = res.get("metadatas", [[]])[0]
            distances = res.get("distances", [[]])[0]
            for doc, meta, dist in zip(docs, metas, distances):
                results.append({"source": source, "content": doc,
                                "metadata": meta, "distance": dist})
        results.sort(key=lambda x: x["distance"])
        return results[:k]

    def graph_search(self, entity: str, hops: int = 1) -> list:
        """从指定实体出发，沿关系做 N 跳扩展，返回涉及到的三元组列表。"""
        # 【设计点 6】多跳关系扩展是图谱核心能力。
        if not self.kg.get_entity(entity):
            return []
        seen = set()
        frontier = {entity}
        triples = []
        for _ in range(hops):
            next_frontier = set()
            for node in frontier:
                for r in self.kg.neighbors(node, direction="both"):
                    key = (r["subject"], r["predicate"], r["object"])
                    if key in seen:
                        continue
                    seen.add(key)
                    triples.append(r)
                    next_frontier.add(r["object"] if r["_direction"] == "out" else r["subject"])
            frontier = next_frontier - {entity}
            if not frontier:
                break
        return triples

    def hybrid_search(self, query: str, k: int = 3, hops: int = 1,
                      anchor_entities: Optional[list] = None) -> dict:
        """
        混合检索：先向量找入口，再用图谱做关系扩展。
        - anchor_entities：可显式指定从哪些实体出发做图谱扩展；
          若为 None，则在向量结果的句子里粗暴扫描已知实体名命中。
        """
        # 1) 向量层：找最相关的语义片段
        vector_hits = self.vector_search(query, k=k)

        # 2) 决定图谱入口实体
        if anchor_entities:
            anchors = list(anchor_entities)
        else:
            anchors = []
            known = list(self.kg.data["entities"].keys())
            for hit in vector_hits:
                content = hit["content"]
                for ent in known:
                    if ent in content and ent not in anchors:
                        anchors.append(ent)

        # 3) 图谱层：沿关系扩展
        graph_hits = []
        for ent in anchors:
            graph_hits.extend(self.graph_search(ent, hops=hops))

        return {
            "query": query,
            "anchors": anchors,
            "vector": vector_hits,
            "graph": graph_hits,
        }


# ============================================================
# 三、使用示例
# ============================================================
if __name__ == "__main__":
    memory = LongTermMemoryKG(
        persist_directory="./chroma_memory_kg",
        kg_path="./kg_memory.json",
    )

    # ---------- 1) 用户画像（覆盖语义） ----------
    memory.update_profile("name", "小明")
    memory.update_profile("role", "后端工程师")
    memory.save_preference("编程语言", "喜欢用 Python")
    memory.save_preference("回答风格", "喜欢简洁的回答，带代码示例")

    # ---------- 2) 知识图谱实体 + 关系（双写到向量库） ----------
    memory.add_entity("小明", etype="person")
    memory.add_entity("用户中心项目", etype="project")
    memory.add_entity("FastAPI", etype="tech")
    memory.add_entity("团队A", etype="org")
    memory.add_entity("Web 框架", etype="category")

    memory.add_relation("小明", "负责", "用户中心项目")
    memory.add_relation("小明", "属于", "团队A")
    memory.add_relation("用户中心项目", "使用", "FastAPI")
    memory.add_relation("FastAPI", "属于类型", "Web 框架")

    # ---------- 3) 纯向量检索（语义近邻） ----------
    print("=== 向量检索：query='Python' ===")
    for i, r in enumerate(memory.vector_search("Python", k=3), 1):
        print(f"  {i}. [{r['source']}] {r['content']}  (distance={r['distance']:.4f})")

    # ---------- 4) 纯图谱检索（关系扩展） ----------
    print("\n=== 图谱检索：从 '小明' 出发扩展 2 跳 ===")
    for r in memory.graph_search("小明", hops=2):
        print(f"  ({r['subject']}) -[{r['predicate']}]-> ({r['object']})  "
              f"[{r['_direction']}]")

    # ---------- 5) 多跳路径推理 ----------
    print("\n=== 路径推理：'小明' → 'FastAPI' (max_hops=3) ===")
    for path in memory.kg.find_path("小明", "FastAPI", max_hops=3):
        chain = " → ".join([f"({t['subject']})-[{t['predicate']}]->({t['object']})"
                            for t in path])
        print(f"  {chain}")

    # ---------- 6) 混合检索：向量找入口 + 图谱沿关系扩展 ----------
    print("\n=== 混合检索：query='Python', anchor=['小明'] ===")
    result = memory.hybrid_search("Python", k=3, hops=2, anchor_entities=["小明"])
    print(f"  入口实体: {result['anchors']}")
    print("  向量结果:")
    for v in result["vector"]:
        print(f"    - [{v['source']}] {v['content']}  (distance={v['distance']:.4f})")
    print("  图谱扩展:")
    for g in result["graph"]:
        print(f"    - ({g['subject']}) -[{g['predicate']}]-> ({g['object']})")

