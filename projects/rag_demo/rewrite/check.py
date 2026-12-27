# -*- coding: utf-8 -*-
"""
Step 1–5 精写对拍脚本：把自己 rewrite/ 里的实现和原版逐关比对。

用法：
  & "E:\anaconda\envs\ai-app\python.exe" check.py        # 跑全部 5 关（逐关判分，不中断）
  & "E:\anaconda\envs\ai-app\python.exe" check.py 1      # 只跑第 1 关
  & "E:\anaconda\envs\ai-app\python.exe" check.py 3      # 只跑第 3 关

顺序：先跑 my_chunker.py 生成 my_chunks.json，再跑 my_embed_store.py 建 my_milvus.db，
      然后逐关 check；第 5 关需要本地 Strata 8080 在线。
"""

import sys
from pathlib import Path

REWRITE_DIR = Path(__file__).resolve().parent
RAG_DEMO_DIR = REWRITE_DIR.parent
sys.path.insert(0, str(REWRITE_DIR))
sys.path.insert(0, str(RAG_DEMO_DIR))

QUESTIONS = [
    "默认气体报警阈值是多少？",
    "主控板级维修流程是什么？",
    "2027年考研国家线是多少？",
]


def stage1():
    """Step 1：切分结果逐块与原版完全一致。"""
    import chunker
    import my_chunker

    assert my_chunker.clean_text("  a  \n\n  b \n") == chunker.clean_text("  a  \n\n  b \n")
    samples = [
        ("0123456789" * 30, 150, 30),
        ("abcdefghij", 6, 3),
        ("短文本", 150, 30),
        ("", 150, 30),
    ]
    for text, size, overlap in samples:
        a = chunker.split_text(text, size, overlap)
        b = my_chunker.split_text(text, size, overlap)
        assert b == a, f"split_text({size},{overlap}) 不一致: 原版 {a} vs 你的 {b}"

    if not my_chunker.OUT_PATH.exists():
        raise FileNotFoundError("先运行 python my_chunker.py 生成 my_chunks.json")
    a = chunker.load_and_chunk()
    b = my_chunker.load_and_chunk()
    assert b == a, f"load_and_chunk 不一致: 原版 {len(a)} 块 vs 你的 {len(b)} 块"
    return f"clean_text + 4 组 split_text + 全量 {len(a)} 块逐字段一致"


def stage2():
    """Step 2：问题向量与原版同空间（余弦≈1），库行数一致。"""
    import embed_store
    import my_embed_store

    if not my_embed_store.DB_PATH.exists():
        raise FileNotFoundError("先运行 python my_embed_store.py 建 my_milvus.db")

    va = embed_store.embed_query("默认气体报警阈值是多少？")
    vb = my_embed_store.embed_query("默认气体报警阈值是多少？")
    cos = float(va @ vb) / (float(va @ va) ** 0.5 * float(vb @ vb) ** 0.5)
    assert cos > 0.9999, f"问题向量余弦仅 {cos:.6f}，模型或归一化不对"

    ca = embed_store.MilvusClient(uri=str(embed_store.DB_PATH))
    cb = embed_store.MilvusClient(uri=str(my_embed_store.DB_PATH))
    ra = ca.get_collection_stats(embed_store.COLLECTION_NAME)["row_count"]
    rb = cb.get_collection_stats(my_embed_store.COLLECTION_NAME)["row_count"]
    ca.close()
    cb.close()
    assert rb == ra == 38, f"行数不对: 原版 {ra} vs 你的 {rb}"
    return f"问题向量余弦={cos:.6f}，两边向量库均 {ra} 行"


def stage3():
    """Step 3：3 个问题的粗筛 Top10，chunk_id 与分数逐条一致。"""
    import retriever
    import my_retriever

    for q in QUESTIONS:
        a = retriever.retrieve(q)
        b = my_retriever.retrieve(q)
        assert [x["chunk_id"] for x in b] == [x["chunk_id"] for x in a], (
            f"「{q}」chunk_id 顺序不一致:\n  原版 {[x['chunk_id'] for x in a]}\n  你的 {[x['chunk_id'] for x in b]}"
        )
        for x, y in zip(a, b):
            assert abs(x["score"] - y["score"]) < 1e-3, f"「{q}」分数不一致: {x['score']} vs {y['score']}"
    return "3 题粗筛 chunk_id 顺序 + 分数全部一致"


def stage4():
    """Step 4：同一批粗筛候选下，精排 Top3 顺序与 logit 一致。"""
    import retriever
    import reranker
    import my_reranker

    for q in QUESTIONS[:2]:
        coarse = retriever.retrieve(q)
        a = reranker.rerank(q, coarse)
        b = my_reranker.rerank(q, coarse)
        assert [x["chunk_id"] for x in b] == [x["chunk_id"] for x in a], (
            f"「{q}」精排顺序不一致:\n  原版 {[x['chunk_id'] for x in a]}\n  你的 {[x['chunk_id'] for x in b]}"
        )
        for x, y in zip(a, b):
            assert abs(x["rerank_score"] - y["rerank_score"]) < 1e-3, (
                f"「{q}」logit 不一致: {x['rerank_score']} vs {y['rerank_score']}"
            )
    return "2 题精排 Top3 顺序 + logit 全部一致"


def stage5():
    """Step 5：3 题生成结果核对（拒答规则 + 关键事实 + 出处，不重复调用原版模型）。"""
    import my_generator

    refuse = "资料中未找到相关内容，无法回答"
    for q in QUESTIONS:
        res = my_generator.answer(q)
        ans = res["answer"]
        if q in QUESTIONS[1:]:
            assert refuse in ans, f"「{q}」应拒答，却答了: {ans[:80]}"
            assert res["sources"] == [], f"「{q}」拒答时 sources 应为空"
        else:
            assert "800 ppm" in ans, f"「{q}」没命中关键事实 800 ppm: {ans[:120]}"
            assert res["sources"], f"「{q}」缺出处"
    return "能答命中 800 ppm + 带出处；两题拒答生效（耗时约 1–2 分钟）"


STAGES = [
    ("Step 1 切分", stage1),
    ("Step 2 嵌入建库", stage2),
    ("Step 3 粗筛", stage3),
    ("Step 4 精排", stage4),
    ("Step 5 生成", stage5),
]


def main():
    only = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else None
    passed = 0
    for i, (name, fn) in enumerate(STAGES, start=1):
        if only and only != i:
            continue
        try:
            detail = fn()
            print(f"PASS  {name}  -> {detail}")
            passed += 1
        except Exception as e:
            print(f"FAIL  {name}  -> {type(e).__name__}: {e}")
    total = 1 if only else len(STAGES)
    print(f"\n{passed}/{total} 关通过")


if __name__ == "__main__":
    main()
