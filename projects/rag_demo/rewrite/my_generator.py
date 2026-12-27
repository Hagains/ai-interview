# -*- coding: utf-8 -*-
"""
Step 5 精写：生成答案（RAG 最后一步）
合上原版 generator.py，自己敲。

要求：
1. 从自己的模块复用：my_retriever.retrieve、my_reranker.rerank
   从上级目录复用已经写好的 llm_client.LLMClient（requests 封装不用重写）
2. SYSTEM_PROMPT：规定「只依据参考资料、不得编造、资料没有或明确不提供就只回答
   「资料中未找到相关内容，无法回答」、回答了就在末尾标「依据：《文件名》第 N 块」」
3. build_context(candidates)：把候选拼成带编号和出处的文本，如
   "[1] 来源：xxx 第 4 块\n正文\n\n[2] ..."
4. answer(query) 返回 {"answer": ..., "sources": [...]}：
   - coarse = retrieve(query)，为空直接拒答（不调模型）
   - fine = rerank(query, coarse)，为空直接拒答
   - context = build_context(fine)
   - LLMClient().ask(query, context=context, system_prompt=SYSTEM_PROMPT)
   - sources = [f"{c['source']} 第 {c['index']} 块" for c in fine]
5. main()：跑 3 个演示问题，落盘到 rewrite/my_answers.json

自测：写完后运行 check.py 第 5 关（会调本地模型，需先启动 Strata 8080）。
"""

import json
import sys
from pathlib import Path

# 让上级 rag_demo 目录可导入，复用现成的 LLMClient
RAG_DEMO_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAG_DEMO_DIR))

from my_retriever import retrieve
from my_reranker import rerank
from llm_client import LLMClient

OUT_PATH = Path(__file__).resolve().parent / "my_answers.json"

SYSTEM_PROMPT = ""   # TODO: 写出 system 规则


def build_context(candidates):
    """把精排后的候选块拼成带出处的参考资料文本。"""
    raise NotImplementedError


def answer(query):
    """主函数：粗筛 -> 精排 -> 拼资料 -> 调模型，返回 {"answer", "sources"}。"""
    raise NotImplementedError


def main():
    """演示三种情况并落盘。"""
    raise NotImplementedError


if __name__ == "__main__":
    main()
