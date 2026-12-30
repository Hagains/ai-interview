# -*- coding: utf-8 -*-
"""全量 2050 块原文向量化入库，作为 Bank RAG 的本地检索底座。

按执行顺序：
    1. 读 data/bank_rag/chunks.json（2050 块，带 doc_id / source / pdf_file / page）
    2. 复用 embed_store.get_embed_model()（本地 bge-small-zh-v1.5，512 维，不出本机）
    3. 本地 Milvus Lite 建集合 bank_rag（COSINE + FLAT，显式 schema）
    4. insert + load_collection，落盘 data/bank_rag/milvus.db

元数据里保留 page，评测时可直接校验「页码溯源」是否正确。

运行：
    E:/anaconda/envs/ai-app/python.exe bank_pipeline/build_rag_store.py
"""

import json
import sys
from pathlib import Path

from pymilvus import DataType, MilvusClient

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
from embed_store import get_embed_model  # 单例 bge-small-zh-v1.5

CHUNKS_PATH = BASE_DIR / "data" / "bank_rag" / "chunks.json"
DB_PATH = BASE_DIR / "data" / "bank_rag" / "milvus.db"
COLLECTION = "bank_rag"
VECTOR_DIM = 512


def create_collection(client):
    schema = client.create_schema(auto_id=False, enable_dynamic_field=False)
    schema.add_field(field_name="id", datatype=DataType.INT64, is_primary=True)
    schema.add_field(field_name="vector", datatype=DataType.FLOAT_VECTOR, dim=VECTOR_DIM)
    schema.add_field(field_name="text", datatype=DataType.VARCHAR, max_length=4096)
    schema.add_field(field_name="source", datatype=DataType.VARCHAR, max_length=256)
    schema.add_field(field_name="chunk_id", datatype=DataType.VARCHAR, max_length=256)
    schema.add_field(field_name="doc_id", datatype=DataType.VARCHAR, max_length=32)
    schema.add_field(field_name="pdf_file", datatype=DataType.VARCHAR, max_length=256)
    schema.add_field(field_name="page", datatype=DataType.INT64)
    schema.add_field(field_name="page_index", datatype=DataType.INT64)
    schema.add_field(field_name="index", datatype=DataType.INT64)
    schema.add_field(field_name="chars", datatype=DataType.INT64)

    index_params = client.prepare_index_params()
    index_params.add_index(field_name="vector", metric_type="COSINE", index_type="FLAT")
    client.create_collection(collection_name=COLLECTION, schema=schema, index_params=index_params)


def main():
    chunks = json.loads(CHUNKS_PATH.read_text(encoding="utf-8"))
    print(f"读取 {len(chunks)} 块，开始本地 bge-small-zh-v1.5 向量化...")
    model = get_embed_model()
    vectors = model.encode([c["text"] for c in chunks], normalize_embeddings=True,
                           show_progress_bar=True, batch_size=64)

    client = MilvusClient(uri=str(DB_PATH))
    if client.has_collection(COLLECTION):
        client.drop_collection(COLLECTION)
    create_collection(client)

    rows = []
    for idx, c in enumerate(chunks):
        rows.append({
            "id": idx,
            "vector": vectors[idx].tolist(),
            "text": c["text"],
            "source": c["source"],
            "chunk_id": c["chunk_id"],
            "doc_id": c["doc_id"],
            "pdf_file": c["pdf_file"],
            "page": c["page"],
            "page_index": c["page_index"],
            "index": c["index"],
            "chars": c["chars"],
        })

    client.insert(collection_name=COLLECTION, data=rows)
    client.load_collection(collection_name=COLLECTION)
    count = client.get_collection_stats(COLLECTION)["row_count"]
    print(f"本地向量库已写入 {count} 条 -> {DB_PATH}")
    client.close()


if __name__ == "__main__":
    main()
