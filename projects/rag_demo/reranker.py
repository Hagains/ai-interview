# -*- coding: utf-8 -*-
"""
Step 4：精排（Cross-encoder Rerank）
作用：把 Step3 粗筛出的 Top10 候选，和「问题」一一拼成对送进重排模型，
      按相关性分数重新排序，取最准的 Top3 交给 Step5 生成答案。

为什么要有这一步：
  Step3 的 Bi-encoder 是「问题单独编码、每块单独编码、最后算一次点积」，
  块向量提前算好存库所以快，但看不到问题和原文之间的逐词对应，容易词面误命中。
  Cross-encoder 把 (问题, 候选块) 一起送进模型逐词交互，准但慢，
  所以只放在粗筛之后、只处理 10 块。

【怎么读这个文件】从上往下读就是执行顺序：
  1. get_model()  懒加载重排模型（只加载一次，缓存起来）
  2. rerank()     主函数：拼成对 -> 打分 -> 排序 -> 取 Top3
  3. main()       演示：对比粗筛顺序和精排顺序
"""

import os

# 和 Step2 一样：走 hf-mirror 普通 HTTP，禁用 xet（xet 过代理只有 ~50KB/s）
# 必须在 import sentence_transformers 之前设置才生效
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")

from sentence_transformers import CrossEncoder

# 直接复用 Step3 的粗筛函数，不重复检索逻辑
from retriever import retrieve

RERANK_MODEL = "BAAI/bge-reranker-base"  # 和 bge 嵌入同家族的中文重排模型
TOP_N = 3                                # 精排后只留 3 块喂给 Step5，省 token、降噪声

# 模块级缓存：模型约 1GB，每次调用都加载会又慢又占内存
_model = None


def get_model():
    """懒加载 CrossEncoder：第一次调用时下载并加载，之后直接复用。"""
    global _model  # 声明要改的是模块级变量 _model，而不是新建局部变量
    if _model is None:
        _model = CrossEncoder(RERANK_MODEL)
    return _model


def rerank(query, candidates, top_n=TOP_N):
    """
    精排主函数：输入一个问题 + Step3 返回的候选列表，返回重排后的 Top-N。
    每项在 Step3 原 dict 基础上多一个 "rerank_score" 字段（越大越相关）。
    粗筛返回空列表时直接返回 []，不用加载模型。
    """
    if not candidates:
        return []

    # ① 拼成 (问题, 候选正文) 的成对列表，这是 Cross-encoder 要求的输入格式
    pairs = [(query, c["text"]) for c in candidates]

    # ② 一次性预测所有对，返回一维 numpy 数组：每个元素是一对的相关性 logit
    #    注意：这是 logit（可正可负、越大越相关），不是 0~1 的余弦，不能套 0.43
    scores = get_model().predict(pairs)

    # ③ 把分数挂回原来的候选 dict（dict(c) 复制一份，不改 Step3 的原始数据）
    scored = []
    for c, s in zip(candidates, scores):
        item = dict(c)
        item["rerank_score"] = round(float(s), 4)
        scored.append(item)

    # ④ 按重排分数从高到低排序，取前 top_n 块
    scored.sort(key=lambda x: x["rerank_score"], reverse=True)
    return scored[:top_n]


def main():
    """演示：同一批问题，对比粗筛 Top3 和精排 Top3 的顺序变化。"""
    questions = [
        "默认气体报警阈值是多少？",
        "主控板级维修流程是什么？",   # 词面像但无答案，看精排能不能把它压下去
        "2027年考研国家线是多少？",   # 粗筛直接返回空
    ]
    for q in questions:
        print(f"\n问题：{q}")
        coarse = retrieve(q)          # Step3：粗筛 Top10（已按余弦降序）
        if not coarse:
            print("  -> 粗筛无结果，跳过精排")
            continue
        print("  粗筛前3：")
        for it in coarse[:3]:
            print(f"     cos={it['score']:.4f} | {it['chunk_id']}")
        fine = rerank(q, coarse)      # Step4：精排 Top3
        print("  精排后3：")
        for it in fine:
            print(f"     logit={it['rerank_score']:.4f} | {it['chunk_id']} | {it['text'][:45].replace(chr(10), ' ')}")


if __name__ == "__main__":
    main()
