# -*- coding: utf-8 -*-
"""
Step 2：嵌入 + 建向量库（Embedding & Vector Store）
作用：读 Step 1 产出的 data/chunks.json，把每块 text 变成 512 维向量，
      连同原文和出处一起存进本地 Milvus Lite 向量库 data/milvus.db。

对应 RAG 四大支柱的第二根：Embedding。
下一步 Step 3 的「粗筛」会拿问题也过一遍同一个模型，再用 COSINE 余弦相似度检索。

为什么用 Milvus Lite（而不是 Chroma）：
  Milvus Lite 是工业级向量库 Milvus 的单机本地版，和公司线上 Milvus 共用同一套
  MilvusClient API——将来把 uri 从本地路径换成服务器地址就能平滑迁移，代码不用重写。

【怎么读这个文件】从上往下读就是执行顺序：
  1. 先看 build_store()：整个 Step 2 的主流程，所有动作都排在这里
  2. 它调用 load_chunks()：读回 chunks.json
  3. 它调用 create_collection(client)：建 Milvus 表结构
  4. embed_query() 现在不执行，是留给 Step 3 查库用的
  5. 最底下 if __name__ == "__main__" 是程序入口，直接调 build_store()
"""

import json                 # 读 chunks.json
import os                   # 设置模型下载镜像的环境变量
from pathlib import Path    # 处理路径

# 国内直连 HuggingFace 经常超时，这里换成国内镜像下载 bge 模型
# setdefault 的意思是：如果你自己已经设过 HF_ENDPOINT，就不覆盖
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
# huggingface-hub 新版的 hf-xet 加速协议在代理下只有 ~50KB/s，禁掉改走普通 HTTP（约 3.5MB/s）
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")

from pymilvus import DataType, MilvusClient            # Milvus Lite 的客户端和字段类型
from sentence_transformers import SentenceTransformer   # 把文字变向量的模型库

# 和 chunker.py 一样，用 __file__ 定位项目根目录，文件夹搬走也不用改代码
BASE_DIR = Path(__file__).resolve().parent
CHUNKS_PATH = BASE_DIR / "data" / "chunks.json"   # Step 1 的产物（输入）
DB_PATH = BASE_DIR / "data" / "milvus.db"         # 向量库路径（输出，Milvus Lite 3.x 会建目录）

# 嵌入模型名：bge-small-zh-v1.5 是中文小模型，输出固定 512 维，约 100MB
# 关键规矩：Step 2 建库和 Step 3 查库必须用同一个模型，换模型要重建整个库
EMBED_MODEL = "BAAI/bge-small-zh-v1.5"
COLLECTION_NAME = "rag_demo"   # 集合名，相当于数据库里的一张表
VECTOR_DIM = 512               # 向量维度，必须和 bge-small-zh-v1.5 的输出一致


def build_store():
    """主干：读 chunk -> 向量化 -> 写入 Milvus Lite 向量库。"""
    chunks = load_chunks()
    print(f"读取到 {len(chunks)} 个 chunk，开始加载嵌入模型 {EMBED_MODEL} ...")

    # 首次运行会下载模型到本机缓存（C:/Users/18462/.cache/huggingface），之后离线也能用
    model = SentenceTransformer(EMBED_MODEL)

    # 只把 text 正文喂给模型；source / index 这些元数据不参与向量计算
    texts = [c["text"] for c in chunks]

    # encode 把每句话压成一个 512 维向量
    # normalize_embeddings=True 做 L2 归一化：归一化后余弦相似度直接等于点积
    vectors = model.encode(texts, normalize_embeddings=True, show_progress_bar=True)
    print(f"向量化完成，shape = {vectors.shape}  (行数=chunk数, 列数=512维)")

    # MilvusClient 传本地路径就是 Milvus Lite 模式；换服务器时只需改成 uri="http://host:19530"
    client = MilvusClient(uri=str(DB_PATH))

    # 重复跑本脚本时先删掉旧集合再重建，避免 schema 冲突和重复数据
    if client.has_collection(COLLECTION_NAME):
        client.drop_collection(COLLECTION_NAME)
    create_collection(client)

    # 组织成 Milvus 要的行格式：一个 dict 就是一行，字段名和 schema 一一对应
    rows = [
        {
            "id": idx,                  # 主键，用 0,1,2... 顺序编号
            "vector": vectors[idx].tolist(),   # numpy 数组转成 list of float
            "text": c["text"],          # 原文（命中后拼进 user_prompt）
            "source": c["source"],      # 来源文件名（带引用用）
            "chunk_id": c["chunk_id"],  # 唯一编号
            "index": c["index"],        # 这篇里的第几块
            "chars": c["chars"],        # 字符数
        }
        for idx, c in enumerate(chunks)
    ]

    client.insert(collection_name=COLLECTION_NAME, data=rows)

    # Milvus 特有：集合刚建好是 released 状态，必须 load 到内存才能 search/query
    # （Chroma 没这一步，这是换库时最容易漏的一行）
    client.load_collection(collection_name=COLLECTION_NAME)

    print(f"向量库已写入 {client.get_collection_stats(COLLECTION_NAME)['row_count']} 条，位置: {DB_PATH}")
    client.close()


def load_chunks():
    """读回 Step 1 存好的 chunks.json，返回 chunk 字典列表。"""
    with open(CHUNKS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def create_collection(client):
    """在 Milvus 里建一张表，声明每列的名字、类型和向量索引。"""
    # Milvus 和 Chroma 最大的不同：字段要提前声明（schema），不能随便塞
    # auto_id=False 表示 id 由我们自己给（用 0,1,2...），方便和 chunk 对应
    # enable_dynamic_field=False 表示不许 insert 时临时塞未声明的列
    schema = client.create_schema(auto_id=False, enable_dynamic_field=False)

    # 主键：整数 id，必须唯一
    schema.add_field(field_name="id", datatype=DataType.INT64, is_primary=True)
    # 向量列：FLOAT_VECTOR 类型，固定 512 维
    schema.add_field(field_name="vector", datatype=DataType.FLOAT_VECTOR, dim=VECTOR_DIM)
    # 正文和出处：字符串/整数元数据，检索命中后一并取回，用来拼 prompt 和带引用
    schema.add_field(field_name="text", datatype=DataType.VARCHAR, max_length=4096)
    schema.add_field(field_name="source", datatype=DataType.VARCHAR, max_length=256)
    schema.add_field(field_name="chunk_id", datatype=DataType.VARCHAR, max_length=256)
    schema.add_field(field_name="index", datatype=DataType.INT64)
    schema.add_field(field_name="chars", datatype=DataType.INT64)

    # 给向量列建索引：COSINE = 余弦相似度（和归一化向量配合），FLAT = 精确暴力搜索
    # 38 条数据用 FLAT 就够，数据量上百万时再换 IVF_FLAT / HNSW 近似索引
    index_params = client.prepare_index_params()
    index_params.add_index(
        field_name="vector",
        metric_type="COSINE",
        index_type="FLAT",
    )

    client.create_collection(
        collection_name=COLLECTION_NAME,
        schema=schema,
        index_params=index_params,
    )


# 单例嵌入模型：和 retriever 的 Milvus 连接同理，
# 30 题评测里每题都重新 SentenceTransformer(...) 会反复加载 61MB 权重、
# 还可能触发 hf-mirror 429 限流，所以整个进程只加载一次。
_embed_model = None


def get_embed_model():
    """懒加载并缓存嵌入模型。"""
    global _embed_model
    if _embed_model is None:
        _embed_model = SentenceTransformer(EMBED_MODEL)
    return _embed_model


def embed_query(question):
    """把用户问题也变成向量（Step 3 粗筛会调用它），必须和建库用同一个模型。"""
    return get_embed_model().encode([question], normalize_embeddings=True)[0]


if __name__ == "__main__":
    try:
        build_store()
    except Exception as e:
        print("建库失败:", e)
