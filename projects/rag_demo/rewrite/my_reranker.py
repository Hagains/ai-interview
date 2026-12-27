# -*- coding: utf-8 -*-
"""
Step 4 精写：精排（Cross-encoder Rerank）
合上原版 reranker.py，自己敲。

要求：
1. import 之前设 HF_ENDPOINT / HF_HUB_DISABLE_XET 两行环境变量
2. from sentence_transformers import CrossEncoder
   from my_retriever import retrieve
3. RERANK_MODEL = "BAAI/bge-reranker-base"，TOP_N = 3
4. 模块级 _model = None + get_model() 懒加载（global _model）
5. rerank(query, candidates, top_n=TOP_N)：
   - if not candidates: return []（粗筛为空时连 1GB 模型都不加载）
   - pairs = [(query, c["text"]) for c in candidates]（只送 text，元数据不参与打分）
   - scores = get_model().predict(pairs)（相关性 logit，越大越相关，不是余弦、不能套 0.43）
   - zip 遍历，dict(c) 复制一份再加 "rerank_score"（round 4 位），不改原 dict
   - 按 rerank_score 降序 sort，取 [:top_n]
6. main()：对比粗筛前3和精排后3

自测：写完后运行 check.py 第 4 关，与原版逐条对拍。
"""

import os

# ① 两行环境变量必须写在 sentence_transformers import 之前
# TODO

# ② 导入 CrossEncoder 和自己的粗筛函数
# TODO

RERANK_MODEL = "BAAI/bge-reranker-base"
TOP_N = 3

_model = None


def get_model():
    """懒加载并缓存 CrossEncoder。"""
    raise NotImplementedError


def rerank(query, candidates, top_n=TOP_N):
    """精排主函数：问题 + 候选正文成对打分，返回 Top-N 并带 rerank_score。"""
    raise NotImplementedError


def main():
    """演示粗筛顺序与精排顺序的变化。"""
    raise NotImplementedError


if __name__ == "__main__":
    main()
