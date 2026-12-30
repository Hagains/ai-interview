# -*- coding: utf-8 -*-
"""Wiki × RAG 接通层：Wiki 条目做「结构化索引」，原文块做「可核验证据」。

之前 Wiki 和 RAG 是两套各跑各的：
    Wiki  = data/wiki_entries.json（74 条结构化条目，title / summary / facts）
    RAG   = data/wiki_chunks.json（74 块原文）+ bge 向量 + reranker + LLM
两边其实共用同一批 chunk_id，这一层就把它们接成一条链路：

  问题
    ├── 路 A：Wiki 条目向量检索（title+summary+facts，压缩过的知识，Top10）
    └── 路 B：按文件分组的原文块向量检索（每份文件各 Top10，复用 cross_file_qa）
          ↓ 两路都映射到同一个 chunk_id 空间
        RRF 倒数排名融合（multi_kb/fuse.py）
          ↓ 凭 chunk_id 反查回原文块 + 挂上对应 Wiki 条目
        bge-reranker-base 精排 Top5（reranker.py）
          ↓ 参考资料 =「Wiki 摘要/事实」+「原文正文」
        本地 Qwen 生成答案（llm_client.py），只以原文为准、无则拒答

为什么这么接（面试可讲的三点）：
  1. Wiki 不是拿来直接当答案的，它是「导航层」：术语浓缩、消歧快，弥补 150 字切片
     语义稀薄的问题；
  2. 原文才是唯一事实依据：每条 Wiki 条目都带 chunk_ids，命中后必然反查回原文，
     即使 Wiki 编译有偏差也不会把错误当事实扩散（防幻觉回写）；
  3. 两路共用同一嵌入模型、同一 chunk_id 空间，所以可以直接 RRF 融合，
     再统一走精排和生成，不需要两套检索/生成代码。

运行方式（需先启动本地模型服务，直接用 -q 提问即可）：
    E:/anaconda/envs/ai-app/python.exe wiki/query.py -q "我的毕业设计题目是什么？"
    E:/anaconda/envs/ai-app/python.exe wiki/query.py -q "任务书规定的起止日期是什么？" --retrieve-only
    E:/anaconda/envs/ai-app/python.exe wiki/query.py                   # 不传 -q 则跑内置 3 道示例题
"""

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from embed_store import get_embed_model          # 单例 bge-small-zh-v1.5，和原文块同一语义空间
from reranker import rerank                       # Step4 Cross-encoder 精排
from llm_client import LLMClient                  # 本地 Qwen 客户端
from multi_kb.fuse import rrf_fuse                # RRF 倒数排名融合
from cross_file_qa import (                       # 复用已建好的原文块向量和按文件检索，不重复造轮子
    load_chunks_with_vectors,
    search_per_file,
    RERANK_TOP,
    MIN_SCORE,
)

ENTRIES_PATH = BASE_DIR / "data" / "wiki_entries.json"
ENTRY_VECTOR_PATH = BASE_DIR / "data" / "wiki_entry_vectors.json"
OUT_PATH = BASE_DIR / "data" / "wiki_rag_answers.json"

WIKI_TOP = 10  # Wiki 侧也取 Top10，和每份文件的原文 Top10 平级参与 RRF

SYSTEM_PROMPT = (
    "你是资料问答助手。必须严格依据【参考资料】中的「原文」回答问题，"
    "「Wiki 摘录」只用于快速定位主题，其中的表述不得当作独立事实来源；"
    "不得使用资料以外的知识，不得推测或编造。"
    "如果原文中没有明确答案，或者原文明确说明不提供该内容，"
    "就只回答「资料中未找到相关内容，无法回答」，不要展开解释。"
    "如果回答了，请在末尾用「依据：《文件名》第 N 块」标出出处；"
    "答案涉及多份文件时，每份文件都要分别标出。"
)


def entry_search_text(entry):
    """把一条 Wiki 条目压成适合检索的文本：标题 + 摘要 + 关键事实。

    不放 wiki_id / chunk_ids / source 这些元数据，避免编号污染向量语义。
    相比 150 字原文切片，这段文本是「编译后的浓缩知识」，更容易命中同义提问。
    """
    facts = "；".join(entry.get("facts", []))
    return "\n".join([entry["title"], entry["summary"], facts])


def load_entries(chunk_by_id):
    """读 Wiki 条目，并做一次出处闸门：chunk_ids 反查不到原文的条目直接丢弃。"""
    entries = json.loads(ENTRIES_PATH.read_text(encoding="utf-8"))
    valid = []
    for e in entries:
        cids = e.get("chunk_ids", [])
        if cids and all(cid in chunk_by_id for cid in cids):
            valid.append(e)
    print(f"Wiki 条目：{len(entries)} 条，出处可反查 {len(valid)} 条")
    return valid


def load_entry_vectors(entries):
    """给每条 Wiki 条目算 512 维向量并缓存；缓存键变了才重算。"""
    texts = [entry_search_text(e) for e in entries]
    valid_ids = {e["wiki_id"] for e in entries}

    if ENTRY_VECTOR_PATH.exists():
        cache = json.loads(ENTRY_VECTOR_PATH.read_text(encoding="utf-8"))
        if set(cache.keys()) == valid_ids:
            return {e["wiki_id"]: np.array(cache[e["wiki_id"]], dtype=np.float32) for e in entries}

    print("首次运行，正在给 Wiki 条目算向量（约几秒，只需一次）...")
    model = get_embed_model()
    vectors = model.encode(texts, normalize_embeddings=True)
    cache = {e["wiki_id"]: v.tolist() for e, v in zip(entries, vectors)}
    ENTRY_VECTOR_PATH.write_text(json.dumps(cache), encoding="utf-8")
    print(f"Wiki 条目向量已缓存 -> {ENTRY_VECTOR_PATH}")
    return {e["wiki_id"]: np.array(v, dtype=np.float32) for e, v in zip(entries, vectors)}


def search_wiki(question, entries, entry_vecs, top_k=WIKI_TOP, min_score=MIN_SCORE):
    """路 A：问题 vs Wiki 条目向量，取余弦最高的 Top10 条目。"""
    q_vec = get_embed_model().encode([question], normalize_embeddings=True)[0]
    scored = []
    for e in entries:
        # 向量已 L2 归一化，点积即余弦相似度
        score = float(np.dot(q_vec, entry_vecs[e["wiki_id"]]))
        if score < min_score:
            continue
        scored.append({
            "wiki_id": e["wiki_id"],
            "title": e["title"],
            "summary": e["summary"],
            "facts": e["facts"],
            "chunk_ids": e["chunk_ids"],
            "cos_score": round(score, 4),
        })
    scored.sort(key=lambda x: x["cos_score"], reverse=True)
    return scored[:top_k]


def wiki_hits_to_chunk_group(wiki_hits):
    """把 Wiki 命中展开成「以 chunk_id 为单位」的一路结果，好和原文块一起 RRF。

    条目名次就是这组里的顺序：第 1 名条目贡献 1/(60+1)，第 2 名贡献 1/(60+2)……
    这样 Wiki 命中某块、原文也命中同一块时，RRF 分数会叠加，等价于互相背书。
    """
    group = []
    for hit in wiki_hits:
        for cid in hit["chunk_ids"]:
            group.append({
                "chunk_id": cid,
                "cos_score": hit["cos_score"],
                "wiki_title": hit["title"],
            })
    return group


def build_context(candidates):
    """精排后拼参考资料：每块同时给 Wiki 摘录和原文，且明确以原文为准。"""
    parts = []
    for i, c in enumerate(candidates, start=1):
        head = f"[{i}] 来源：{c['source']} 第 {c['index']} 块"
        if c.get("wiki"):
            w = c["wiki"]
            facts = "；".join(w.get("facts", []))
            head += f" | Wiki 条目：{w['title']}\nWiki 摘录：{w['summary']} 关键事实：{facts}"
        parts.append(f"{head}\n原文：{c['text']}")
    return "\n\n".join(parts)


def answer(question, entries, chunks, vec_map, entry_vecs, retrieve_only=False):
    """单题完整链路：Wiki 检索 + 原文检索 -> RRF -> 反查原文 -> 精排 -> 生成。"""
    chunk_by_id = {c["chunk_id"]: c for c in chunks}
    wiki_by_chunk = {}
    for e in entries:
        for cid in e["chunk_ids"]:
            wiki_by_chunk.setdefault(cid, e)

    # ① 路 A：Wiki 条目检索
    wiki_hits = search_wiki(question, entries, entry_vecs)

    # ② 路 B：原文块按文件分组检索（复用 cross_file_qa）
    per_file = search_per_file(question, chunks, vec_map)

    # ③ 两路丢进同一个 RRF 融合器：文件名一路、Wiki 一路，都是 chunk_id 空间
    groups = dict(per_file)
    groups["wiki"] = wiki_hits_to_chunk_group(wiki_hits)
    fused = rrf_fuse(groups)

    # ④ 凭 chunk_id 反查回原文块，并挂上对应 Wiki 条目（Wiki 不直接生成答案）
    fused_chunks = []
    for item in fused:
        original = chunk_by_id.get(item["chunk_id"])
        if original is None:
            continue
        merged = dict(original)
        merged["rrf_score"] = item["rrf_score"]
        merged["rrf_groups"] = item["rrf_groups"]
        merged["wiki"] = wiki_by_chunk.get(item["chunk_id"])
        fused_chunks.append(merged)

    # ⑤ 精排 Top5：Wiki 和原文都只是候选，最终排序交给 Cross-encoder
    fine = rerank(question, fused_chunks, top_n=RERANK_TOP)

    print(f"  Wiki 命中：{len(wiki_hits)} 条 -> {[h['wiki_id'] for h in wiki_hits[:3]]}")
    print(f"  原文命中：{[f'{k}:{len(v)}块' for k, v in per_file.items()]}")
    print(f"  RRF 融合 Top5：{[x['chunk_id'] for x in fused[:5]]}")
    print(f"  精排 Top5：{[x['chunk_id'] for x in fine]}")

    if retrieve_only:
        return {
            "question": question,
            "wiki_ids": [h["wiki_id"] for h in wiki_hits],
            "files": sorted(per_file.keys()),
            "fused_top": [x["chunk_id"] for x in fused[:10]],
            "fine_ids": [x["chunk_id"] for x in fine],
        }

    if not fine:
        return {
            "question": question,
            "answer": "资料中未找到相关内容，无法回答。",
            "sources": [],
            "wiki_ids": [h["wiki_id"] for h in wiki_hits],
            "files": sorted(per_file.keys()),
        }

    # ⑥ 拼双层参考资料 -> 本地 Qwen 生成，出处标到原文块
    context = build_context(fine)
    reply = LLMClient().ask(question, context=context, system_prompt=SYSTEM_PROMPT)

    # 整题拒答时才不挂参考来源：检索到了相似块 ≠ 这些块支撑了答案。
    # 注意用「整句精确匹配」，不能只判断子串——部分回答里也可能出现「资料中未找到相关内容」
    # （例如复合问题只答出了前半问），那时已答出的部分仍要带出处。
    sources = []
    if reply.strip() != "资料中未找到相关内容，无法回答。":
        for c in fine:
            tag = f"{c['source']} 第 {c['index']} 块"
            if c.get("wiki"):
                tag += f"（Wiki：{c['wiki']['title']}）"
            sources.append(tag)

    return {
        "question": question,
        "answer": reply,
        "sources": sources,
        "wiki_ids": [h["wiki_id"] for h in wiki_hits],
        "files": sorted(per_file.keys()),
        "fused_top": [x["chunk_id"] for x in fused[:10]],
        "fine_ids": [x["chunk_id"] for x in fine],
    }


def main():
    parser = argparse.ArgumentParser(description="Wiki × RAG 接通问答")
    parser.add_argument("--retrieve-only", action="store_true", help="只验证检索与融合，不调大模型")
    parser.add_argument("--question", "-q", action="append", help="直接提问，可重复传多个 -q；不传则跑默认 3 道示例题")
    parser.add_argument("--limit", type=int, default=3, help="默认示例题跑几道（传了 -q 时此项忽略）")
    args = parser.parse_args()

    chunks, vec_map = load_chunks_with_vectors()
    chunk_by_id = {c["chunk_id"]: c for c in chunks}
    entries = load_entries(chunk_by_id)
    entry_vecs = load_entry_vectors(entries)

    # 怎么提问：直接 -q "你的问题"；不传就跑内置 3 道示例题
    questions = args.question or [
        "我的毕业设计题目是什么？课题背景提到哪些室内安全隐患？",
        "任务书规定的起止日期是什么？开题报告里列了哪些硬件模块？",
        "2027年考研国家线是多少？",
    ][:args.limit]

    records = []
    for i, q in enumerate(questions, 1):
        print(f"\n[{i}/{len(questions)}] {q}")
        records.append(answer(q, entries, chunks, vec_map, entry_vecs, args.retrieve_only))

    if not args.retrieve_only:
        OUT_PATH.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n结果已存 -> {OUT_PATH}")


if __name__ == "__main__":
    main()
