# -*- coding: utf-8 -*-
"""
Step 3：粗筛（Embedding 余弦检索）
作用：把用户问题变成 512 维向量，去 Milvus 里和 38 个块向量算余弦相似度，
      取最像的 Top-10；全部低于 0.43 就返回空列表（触发拒答）。

对应 RAG 四大支柱第二根 Embedding 的「检索应用」。
下一步 Step 4 会把这 Top-10 交给 Reranker 精排 Top-3。

【怎么读这个文件】从上往下读就是执行顺序：
  1. retrieve()  主函数：问题向量化 -> Milvus 检索 -> 按阈值过滤
  2. main()      演示：跑一个能命中的问题和一个人为拒答的问题
"""

from pymilvus import MilvusClient

# 直接复用 Step 2 已经写好的东西，不重复造轮子
from embed_store import embed_query, DB_PATH, COLLECTION_NAME

TOP_K = 10        # 粗筛先多捞 10 块，留给 Step 4 精排挑 3 块
MIN_SCORE = 0.43  # 安全拒答线：最高分都不到 0.43，说明库里没相关内容

# 单例连接：整个进程只建一次 MilvusClient。
# 若每次 retrieve() 都新建+close，pymilvus 连接管理器反复重连会触发
# gRPC "Too many pings" (ENHANCE_YOUR_CALM)，跑多题评测时必崩。
_client = None


def get_client():
    """懒加载并缓存 MilvusClient，同时把集合 load 进内存（只做一次）。"""
    global _client
    if _client is None:
        _client = MilvusClient(uri=str(DB_PATH))
        _client.load_collection(collection_name=COLLECTION_NAME)
    return _client


def retrieve(query, top_k=TOP_K, min_score=MIN_SCORE):
    """
    粗筛主函数：输入一个问题，返回相关的候选 chunk 列表。
    每项形如 {"score": 0.6722, "text": "...", "source": "...", "chunk_id": "...", "index": 0}
    如果全部低于阈值，返回空列表 []（交给上层拒答）。
    """
    # ① 问题过同一个 bge 模型，变成 512 维向量（和建库同一空间才能比）
    q_vec = embed_query(query)

    # ② 连到同一个 Milvus Lite 向量库（首次连接时自动 load_collection）
    client = get_client()

    # ③ 用余弦相似度检索，取前 top_k 名，同时把正文和元数据一起取回
    #    data 要传二维列表 [向量]，limit 是最多返回几条
    #    output_fields 指定除了向量以外还要取回哪些列
    hits = client.search(
        collection_name=COLLECTION_NAME,
        data=[q_vec.tolist()],
        limit=top_k,
        output_fields=["text", "source", "chunk_id", "index", "chars"],
        search_params={"metric_type": "COSINE", "params": {}},
    )[0]   # search 返回 [这一组问题的结果]，[0] 取出这一组

    # ④ 过滤掉低于 0.43 的，整理成统一的 dict 列表
    results = []
    for hit in hits:
        score = hit["distance"]   # Milvus 的 COSINE 分数叫 distance，越大越像
        if score < min_score:
            continue              # 低于阈值不要，避免把无关块喂给模型导致编造
        entity = hit["entity"]    # 这一块的正文和元数据
        results.append({
            "score": round(score, 4),
            "text": entity["text"],
            "source": entity["source"],
            "chunk_id": entity["chunk_id"],
            "index": entity["index"],
        })

    return results


def main():
    """演示：命中 / 阈值拒答 / 文档明确声明不提供，三种情况。"""
    questions = [
        "默认气体报警阈值是多少？",          # 能命中
        "2027年考研国家线是多少？",          # 完全无关，最高分 < 0.43，触发拒答
        "主控板级维修流程是什么？",          # 命中了「本手册不提供该流程」那块，交给 Step 5 拒答
    ]
    for q in questions:
        print(f"\n问题：{q}")
        items = retrieve(q)
        if not items:
            print("  -> 未检索到相关资料（低于 0.43，应拒答）")
        else:
            print(f"  -> 命中 {len(items)} 块")
            for it in items[:3]:
                print(f"     {it['score']:.4f} | {it['chunk_id']} | {it['text'][:45].replace(chr(10), ' ')}")


if __name__ == "__main__":
    main()
