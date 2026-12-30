# -*- coding: utf-8 -*-
"""
Step 2 精写：嵌入 + 建向量库（合上原版 embed_store.py，自己敲）

要求：
1. 顶部 import 之前先设两行环境变量（HF_ENDPOINT / HF_HUB_DISABLE_XET）
2. 读 rewrite/my_chunks.json（Step 1 你自己的产物）
3. 用 BAAI/bge-small-zh-v1.5 把每块 text 编码成 512 维向量
   normalize_embeddings=True（归一化后余弦=点积）
4. 用 MilvusClient 连到 rewrite/my_milvus.db（独立库，别碰原版 data/milvus.db）
   - 若集合已存在先 drop_collection，再 create_collection
   - schema 字段：id(INT64, primary) / vector(FLOAT_VECTOR, 512) /
     text(VARCHAR 4096) / source(VARCHAR 256) / chunk_id(VARCHAR 256) /
     index(INT64) / chars(INT64)
   - 索引：COSINE + FLAT
5. rows 组织成 dict 列表，insert 后必须 load_collection 才能 search
6. 单例：_embed_model = None + get_embed_model()；embed_query(question) 复用它

自测：写完后运行 python my_embed_store.py 建库，再运行 check.py 第 2 关。
"""

import json
import os
from pathlib import Path

# ① 两行环境变量必须写在 sentence_transformers import 之前
# TODO 
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")

# ② 导入 pymilvus 和 sentence_transformers
# TODO 
from pymilvus import DataType, MilvusClient
from sentence_transformers import SentenceTransformer


BASE_DIR = Path(__file__).resolve().parent.parent
REWRITE_DIR = Path(__file__).resolve().parent
CHUNKS_PATH = REWRITE_DIR / "my_chunks.json"
DB_PATH = REWRITE_DIR / "my_milvus.db"

EMBED_MODEL = "BAAI/bge-small-zh-v1.5"
COLLECTION_NAME = "rag_demo"
VECTOR_DIM = 512


def load_chunks():
    """读回自己的 chunks.json。"""
    with open(CHUNKS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def create_collection(client):
    """建 schema + 向量索引 + 建集合。"""
    schema = client.create_schema(auto_id = False, enable_dynamic_field = False)

    schema.add_field(field_name = 'id', datatype = DataType.INT64, is_primary=True)
    schema.add_field(field_name = 'vector', datatype = DataType.FLOAT_VECTOR, dim =VECTOR_DIM)
    schema.add_field(field_name = 'text', datatype = DataType.VARCHAR, max_length = 4096)
    schema.add_field(field_name = 'source', datatype = DataType.VARCHAR, max_length = 256)
    schema.add_field(field_name = 'chunk_id', datatype=DataType.VARCHAR, max_length=256)
    schema.add_field(field_name = 'index', datatype=DataType.INT64)
    schema.add_field(field_name = 'chars', datatype=DataType.INT64)

    # 【纠错】prepare 不是 propare，拼错会报 AttributeError
    index_params = client.prepare_index_params()
    index_params.add_index(
        field_name = 'vector',
        metric_type = 'COSINE',
        index_type = 'FLAT'
    )

    client.create_collection(
        collection_name = COLLECTION_NAME,
        schema = schema,
        index_params = index_params,
    )

def build_store():
    """主干：读 chunk -> 向量化 -> 建表 -> insert -> load_collection。"""
    chunks = load_chunks()
    print(f"读取到 {len(chunks)} 个 chunk，开始加载嵌入模型 {EMBED_MODEL} ...")

    # 【复用单例】改用 get_embed_model()，避免和 embed_query 重复加载同一份 61MB 权重
    model = get_embed_model()
    
    texts = [c["text"] for c in chunks]

    vectors = model.encode(texts, normalize_embeddings=True, show_progress_bar=True)
    print(f"向量化完成，shape = {vectors.shape}  (行数=chunk数, 列数=512维)")

    client = MilvusClient(uri=str(DB_PATH))

    if client.has_collection(COLLECTION_NAME):
        client.drop_collection(COLLECTION_NAME)
    create_collection(client)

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

    client.load_collection(collection_name=COLLECTION_NAME)

    print(f"向量库已写入 {client.get_collection_stats(COLLECTION_NAME)['row_count']} 条，位置: {DB_PATH}")
    client.close()

_embed_model = None


def get_embed_model():
    """懒加载并缓存嵌入模型。"""
    # global 声明改的是模块级 _embed_model，不是新建局部变量
    global _embed_model
    if _embed_model is None:
        _embed_model = SentenceTransformer(EMBED_MODEL)
    return _embed_model


def embed_query(question):
    """把问题也编成向量，必须和建库同一个模型。"""
    # 传 [question] 包一层列表，返回 [0] 拆出唯一那条的 512 维向量
    return get_embed_model().encode([question], normalize_embeddings=True)[0]


if __name__ == "__main__":
    build_store()
