# -*- coding: utf-8 -*-
"""跨文件检索生成（当前主线，不碰 Milvus / 不碰后端）。

一个问题可能要同时看 3 份真实文档才能答全，链路按执行顺序：
  1. 读 data/wiki_chunks.json（74 块，3 个文件，每块带 source / kb_id / chunk_id）
  2. 用 bge-small-zh-v1.5 给 74 块算向量，缓存到 data/wiki_vectors.json（只算一次）
  3. 问题向量化 -> 按 source 分组，每份文件各自算余弦、各取 Top10
  4. RRF 按名次融合各文件的 Top10（multi_kb/fuse.py）
  5. bge-reranker-base 精排 Top3（复用 reranker.py）
  6. 拼带出处的参考资料 -> 本地 Qwen 生成，资料里没有就拒答
  7. 结果落盘 data/cross_file_answers.json

运行方式（在 rag_demo 目录执行，需先启动本地模型服务）：
    E:/anaconda/envs/ai-app/python.exe cross_file_qa.py
只验证检索与融合、不调大模型（秒出）：
    E:/anaconda/envs/ai-app/python.exe cross_file_qa.py --retrieve-only
"""

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

from embed_store import get_embed_model       # 复用 Step2 的单例嵌入模型
from reranker import rerank                    # 复用 Step4 的精排函数
from llm_client import LLMClient               # 复用本地 Qwen 客户端
from multi_kb.fuse import rrf_fuse             # 上一步写好的 RRF 融合

CHUNKS_PATH = BASE_DIR / "data" / "wiki_chunks.json"
VECTOR_PATH = BASE_DIR / "data" / "wiki_vectors.json"
OUT_PATH = BASE_DIR / "data" / "cross_file_answers.json"

PER_FILE_TOP = 10     # 每份文件各取 Top10
RERANK_TOP = 5        # 跨文件问题常需 2~3 份材料拼答，留 Top5 比 Top3 更不容易漏
MIN_SCORE = 0.30      # 单文件内的粗筛底线，比单库 0.43 放宽，靠 RRF + 精排兜底

SYSTEM_PROMPT = (
    "你是资料问答助手。必须严格依据【参考资料】回答问题，"
    "不得使用资料以外的知识，不得推测或编造。"
    "如果参考资料中没有明确答案，就只回答「资料中未找到相关内容，无法回答」，不要展开解释。"
    "如果回答了，请在末尾用「依据：《文件名》第 N 块」标出出处；"
    "答案涉及多份文件时，每份文件都要分别标出。"
)


def load_chunks_with_vectors():
    """读 74 块，并给每块配 512 维向量；首次算完存盘，之后直接读缓存。"""
    chunks = json.loads(CHUNKS_PATH.read_text(encoding="utf-8"))
    valid_ids = {c["chunk_id"] for c in chunks}

    # 缓存命中条件：块号集合完全一致，否则重算（防止换数据集后用了旧向量）
    if VECTOR_PATH.exists():
        cache = json.loads(VECTOR_PATH.read_text(encoding="utf-8"))
        if set(cache.keys()) == valid_ids:
            vec_map = {cid: np.array(v, dtype=np.float32) for cid, v in cache.items()}
            return chunks, vec_map

    print("首次运行，正在给 74 块算向量（约几秒，只需一次）...")
    model = get_embed_model()
    vectors = model.encode([c["text"] for c in chunks], normalize_embeddings=True)
    cache = {c["chunk_id"]: v.tolist() for c, v in zip(chunks, vectors)}
    VECTOR_PATH.write_text(json.dumps(cache), encoding="utf-8")
    vec_map = {cid: np.array(v, dtype=np.float32) for cid, v in cache.items()}
    print(f"向量已缓存 -> {VECTOR_PATH}")
    return chunks, vec_map


def search_per_file(question, chunks, vec_map, top_k=PER_FILE_TOP, min_score=MIN_SCORE):
    """按文件分组，每份文件内部各排各的 Top10，返回 {文件名: [候选...]}。"""
    q_vec = get_embed_model().encode([question], normalize_embeddings=True)[0]
    groups = defaultdict(list)

    for c in chunks:
        # 向量已 L2 归一化，点积即余弦相似度（越大越像）
        score = float(np.dot(q_vec, vec_map[c["chunk_id"]]))
        if score < min_score:
            continue
        item = dict(c)
        item["cos_score"] = round(score, 4)
        groups[c["source"]].append(item)

    for name in groups:
        groups[name].sort(key=lambda x: x["cos_score"], reverse=True)
        groups[name] = groups[name][:top_k]
    return dict(groups)


def build_context(candidates):
    """把精排后的块拼成带出处的参考资料文本。"""
    parts = []
    for i, c in enumerate(candidates, start=1):
        parts.append(f"[{i}] 来源：{c['source']} 第 {c['index']} 块\n{c['text']}")
    return "\n\n".join(parts)


def answer(question, chunks, vec_map, retrieve_only=False):
    """单题完整链路，返回记录 dict。"""
    per_file = search_per_file(question, chunks, vec_map)
    fused = rrf_fuse(per_file)                     # 各文件名次融合
    # 全量送精排：3 个文件 × Top10 = 最多 30 块，CrossEncoder 打分只要几十毫秒，
    # 截前 15 等于先丢掉一半候选，是上一轮漏检「题目」的原因之一
    fine = rerank(question, fused, top_n=RERANK_TOP)

    print(f"  各文件命中：{[f'{k}:{len(v)}块' for k, v in per_file.items()]}")
    print(f"  融合后 Top5：{[x['chunk_id'] for x in fused[:5]]}")
    print(f"  精排 Top5：{[x['chunk_id'] for x in fine]}")

    if retrieve_only:
        return {"question": question, "files": sorted(per_file.keys()),
                "fused_top": [x["chunk_id"] for x in fused[:10]],
                "fine_ids": [x["chunk_id"] for x in fine]}

    if not fine:
        return {"question": question, "answer": "资料中未找到相关内容，无法回答。",
                "sources": [], "files": sorted(per_file.keys())}

    context = build_context(fine)
    reply = LLMClient().ask(question, context=context, system_prompt=SYSTEM_PROMPT)
    sources = [f"{c['source']} 第 {c['index']} 块" for c in fine]
    return {"question": question, "answer": reply, "sources": sources,
            "files": sorted(per_file.keys()),
            "fine_ids": [x["chunk_id"] for x in fine]}


def main():
    parser = argparse.ArgumentParser(description="跨文件检索生成")
    parser.add_argument("--retrieve-only", action="store_true", help="只验证检索与融合，不调大模型")
    args = parser.parse_args()

    chunks, vec_map = load_chunks_with_vectors()
    questions = [
        "我的毕业设计题目是什么？课题背景提到哪些室内安全隐患？",
        "任务书规定的起止日期是什么？开题报告里列了哪些硬件模块？",
        "2027年考研国家线是多少？",
    ]
    records = []
    for i, q in enumerate(questions, 1):
        print(f"\n[{i}/{len(questions)}] {q}")
        records.append(answer(q, chunks, vec_map, retrieve_only=args.retrieve_only))

    if not args.retrieve_only:
        OUT_PATH.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n结果已存 -> {OUT_PATH}")


if __name__ == "__main__":
    main()
