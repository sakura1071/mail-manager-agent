import os
from dotenv import load_dotenv
from langchain_openai import OpenAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_chroma import Chroma

load_dotenv()

# ========== 第1步：加载文档 ==========
documents = []
for filename in os.listdir("knowledge_base"):
    if filename.endswith(".txt"):
        filepath = os.path.join("knowledge_base", filename)
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()
        documents.append({
            "content": content,
            "metadata": {"source": filename}
        })

print(f"加载了 {len(documents)} 个文档")

# ========== 第2步：文本分块 ==========
text_splitter = RecursiveCharacterTextSplitter(
    chunk_size=300,       # 每块最多 300 个字符
    chunk_overlap=50,     # 相邻块重叠 50 个字符（避免信息断裂）
    separators=["\n\n", "\n", "。", "，", " "],  # 优先在这些位置切分
)

all_chunks = []
all_metadatas = []

for doc in documents:
    chunks = text_splitter.split_text(doc["content"])
    for chunk in chunks:
        all_chunks.append(chunk)
        all_metadatas.append(doc["metadata"])

print(f"分块后共 {len(all_chunks)} 个文本块")
print(f"\n示例文本块:\n{all_chunks[0][:200]}...")

# ========== 第3步：向量化并存入数据库 ==========
embeddings = OpenAIEmbeddings(
    model="doubao-embedding-vision-251215", # 替换为自己的向量模型
    api_key=os.getenv("OPENAI_PLAN_API_KEY"),
    base_url=os.getenv("OPENAI_PLAN_URL"),
    check_embedding_ctx_length=False,
)

vectorstore = Chroma.from_texts(
    texts=all_chunks,
    embedding=embeddings,
    metadatas=all_metadatas,
    persist_directory="./chroma_db",   # 持久化存储路径
)

print("向量知识库构建完成！")

# ========== 测试检索 ==========
results = vectorstore.similarity_search("年假有几天？", k=3)
print(f"\n搜索 '年假有几天？' 的结果：")
for i, r in enumerate(results, 1):
    print(f"\n--- 结果 {i} (来源: {r.metadata['source']}) ---")
    print(r.page_content[:150])
