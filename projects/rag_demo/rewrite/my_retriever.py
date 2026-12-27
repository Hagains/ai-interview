# -*- coding: utf-8 -*-
"""
Step 3 精写：粗筛（问题向量化 + Milvus 余弦检索 + 阈值过滤）
合上原版 retriever.py，自己敲。

要求：
1. 从 my_embed_store 复用 embed_query / DB_PATH / COLLECTION_NAME（不重复加载模型）
2. TOP_K = 10，MIN_SCORE = 0.43
3. 单例连接：_client = None + get_client()，首次连接时 load_collection 一次
   （不要每次 retrieve 都新建/close，否则多题评测报 Too many pings）
4. retrieve(query, top_k=TOP_K, min_score=MIN_SCORE)：
   - q_vec = embed_query(query)
   - client.search(...) 传 data=[q_vec.tolist()]、limit=top_k、
     output_fields=["text","source","chunk_id","index","chars"]、
     search_params={"metric_type":"COSINE","params":{}}，末尾 [0] 拆出唯一问题的命中组
   - 遍历 hits：score = hit["distance"]（COSINE 下越大越像）
     score < min_score 就 continue（先取 Top10 再在 Python 过滤）
   - 整理成 dict：score(round 4位) / text / source / chunk_id / index
   - 全部低于阈值返回 []
5. main()：跑「默认气体报警阈值是多少？」「2027年考研国家线是多少？」看命中与拒答

自测：写完后运行 check.py 第 3 关，与原版逐条对拍。
"""

from pymilvus import MilvusClient

from my_embed_store import embed_query, DB_PATH, COLLECTION_NAME

TOP_K = 10
MIN_SCORE = 0.43

_client = None


def get_client():
    """懒加载并缓存 MilvusClient，同时只 load_collection 一次。"""
    raise NotImplementedError


def retrieve(query, top_k=TOP_K, min_score=MIN_SCORE):
    """粗筛主函数：输入问题，返回相关候选 dict 列表；全部低于阈值返回 []。"""
    raise NotImplementedError


def main():
    """演示命中与拒答。"""
    raise NotImplementedError


if __name__ == "__main__":
    main()
