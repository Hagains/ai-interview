# -*- coding: utf-8 -*-
"""Bank RAG 40 题评测 V2：元数据加权 + Cross-encoder 精排（对比 V1 纯向量基线）。

V1 基线（evaluate_bank.py）：bge 向量粗筛 Top10，文档级 Recall@10 = 0.75。
V2 改进（本脚本，按 badcase 报告方向 1+2 落地）：
    1. 粗筛扩大到 Top50（保住相似文档/版本混淆时的召回上限）
    2. 元数据线索加权：从提问抽属地（成都/上海/苏州）、全国性范围词、年份，
       对照 pdf_file 做加分/减分，专治 A01-A100 措辞高度接近导致的串库
    3. 加权 Top20 送本地 BAAI/bge-reranker-base 精排，取 Top10
全程本地（bge + Milvus Lite + bge-reranker-base），不调在线模型、不调生成模型。

输出：
    data/bank_rag/eval_40_v2.json          逐题明细与汇总
    data/bank_rag/badcase_report_v2.md     V2 badcase 报告
    data/bank_rag/improvement_report.md    V1 vs V2 改进对比
"""

import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")

import numpy as np
import pandas as pd
from pymilvus import MilvusClient
from sentence_transformers import CrossEncoder

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
from bank_pipeline.common import (
    BANK_DIR, CHUNKS_PATH, COARSE_K, COLLECTION, DB_PATH, RERANK_CANDIDATES,
    RERANK_MODEL, REFUSE_BEHAVIORS, TOP_K, XLSX_PATH, meta_bonus,
)
from embed_store import get_embed_model
from bank_pipeline.evaluate_bank import expected_behavior, gold_pages

OUT_JSON = BANK_DIR / "eval_40_v2.json"
OUT_MD = BANK_DIR / "badcase_report_v2.md"
IMPROVE_MD = BANK_DIR / "improvement_report.md"


def retrieve_v2(question, client, model, reranker, top_k=TOP_K):
    q_vec = model.encode([question], normalize_embeddings=True)[0]
    hits = client.search(
        collection_name=COLLECTION,
        data=[q_vec.tolist()],
        limit=COARSE_K,
        output_fields=["text", "source", "chunk_id", "doc_id", "pdf_file", "page", "page_index"],
        search_params={"metric_type": "COSINE", "params": {}},
    )[0]
    coarse = [{"score": round(h["distance"], 4), **h["entity"]} for h in hits]
    for c in coarse:
        c["meta_bonus"] = round(meta_bonus(question, c), 4)
        c["weighted_score"] = round(c["score"] + c["meta_bonus"], 4)
    coarse.sort(key=lambda x: x["weighted_score"], reverse=True)
    candidates = coarse[:RERANK_CANDIDATES]
    if not candidates:
        return []
    pairs = [(question, c["text"]) for c in candidates]
    scores = reranker.predict(pairs)
    for c, s in zip(candidates, scores):
        c["rerank_score"] = round(float(s), 4)
    candidates.sort(key=lambda x: x["rerank_score"], reverse=True)
    return candidates[:top_k]


def main():
    chunks = json.loads(CHUNKS_PATH.read_text(encoding="utf-8"))
    chunk_by_id = {c["chunk_id"]: c for c in chunks}
    txt_by_doc = {}
    for p in sorted((BANK_DIR / "text").glob("*.txt")):
        txt_by_doc[p.stem.split("_", 1)[0]] = p.read_text(encoding="utf-8")

    df = pd.read_excel(XLSX_PATH)
    parts = [group.sample(n=8, random_state=42) for _, group in df.groupby("问题类型")]
    sample = pd.concat(parts, ignore_index=True).sort_values("案例编号")

    client = MilvusClient(uri=str(DB_PATH))
    client.load_collection(collection_name=COLLECTION)
    model = get_embed_model()
    reranker = CrossEncoder(RERANK_MODEL)
    records = []
    for _, row in sample.iterrows():
        q = str(row["测试问题"])
        m = re.search(r"(A\d{2})", str(row["应命中文档"]))
        target_doc = m.group(1) if m else ""
        beh = expected_behavior(row["预期答案"])
        hits = retrieve_v2(q, client, model, reranker)

        doc_ids = [h["doc_id"] for h in hits]
        hit10 = target_doc in doc_ids[:10]
        hit3 = target_doc in doc_ids[:3]
        rank = doc_ids.index(target_doc) + 1 if target_doc in doc_ids else 0
        cite_ok = all(
            h["chunk_id"] in chunk_by_id
            and chunk_by_id[h["chunk_id"]]["source"] == h["source"]
            and chunk_by_id[h["chunk_id"]]["page"] == h["page"]
            for h in hits
        )
        g_pages = gold_pages(target_doc, row["预期答案"], txt_by_doc)
        hit_pages = {h["page"] for h in hits if h["doc_id"] == target_doc}
        page_hit = bool(g_pages and (g_pages & hit_pages))
        is_refuse = beh in REFUSE_BEHAVIORS
        refuse_grounded = (target_doc in doc_ids) if is_refuse else None

        records.append({
            "case_id": row["案例编号"], "type": row["问题类型"], "difficulty": row["难度"],
            "question": q, "target_doc": target_doc, "expected_behavior": beh,
            "hit10": hit10, "hit3": hit3, "rank": rank,
            "top_docs": list(dict.fromkeys(doc_ids[:5])),
            "top_rerank": hits[0]["rerank_score"] if hits else 0.0,
            "top_pages": sorted({(h["doc_id"], h["page"]) for h in hits[:10]})[:6],
            "cite_ok": cite_ok, "gold_pages": sorted(g_pages),
            "page_hit": page_hit, "is_refuse": is_refuse,
            "refuse_grounded": refuse_grounded,
            "expected_answer": str(row["预期答案"])[:300],
        })

    off_topic = []
    for q in ["2027年考研国家线是多少？", "明天重庆天气怎么样？", "如何申请美国旅游签证？"]:
        hits = retrieve_v2(q, client, model, reranker)
        off_topic.append({"question": q, "top_score": hits[0]["score"] if hits else 0.0,
                          "top_rerank": hits[0]["rerank_score"] if hits else 0.0,
                          # cross-encoder 分数 + 余弦双阈值：比纯 0.43 余弦更能识别无关题
                          "safe_refuse": (not hits or hits[0]["rerank_score"] < 0.3
                                          or (hits[0]["score"] < 0.5 and hits[0]["rerank_score"] < 0.7))})

    n = len(records)
    refuse = [r for r in records if r["is_refuse"]]
    summary = {
        "sample_size": n,
        "type_dist": dict(Counter(r["type"] for r in records)),
        "refuse_count": len(refuse),
        "recall@10": sum(r["hit10"] for r in records) / n,
        "recall@3": sum(r["hit3"] for r in records) / n,
        "mrr@3": sum(1 / r["rank"] for r in records if 0 < r["rank"] <= 3) / n,
        "cite_integrity": sum(r["cite_ok"] for r in records) / n,
        "page_trace_rate": sum(r["page_hit"] for r in records) / n,
        "refuse_grounded_rate": (sum(bool(r["refuse_grounded"]) for r in refuse) / len(refuse)) if refuse else None,
        "off_topic_safe_refuse": sum(x["safe_refuse"] for x in off_topic) / len(off_topic),
        "by_type": {
            t: {"count": sum(r["type"] == t for r in records),
                "recall@10": sum(r["hit10"] for r in records if r["type"] == t) / sum(r["type"] == t for r in records),
                "page_trace": sum(r["page_hit"] for r in records if r["type"] == t) / sum(r["type"] == t for r in records)}
            for t in sorted({r["type"] for r in records})
        },
    }
    OUT_JSON.write_text(json.dumps({"summary": summary, "records": records,
                                    "off_topic": off_topic}, ensure_ascii=False, indent=2), encoding="utf-8")

    v1 = json.loads((BANK_DIR / "eval_40.json").read_text(encoding="utf-8"))["summary"]
    keys = ["recall@10", "recall@3", "mrr@3", "cite_integrity", "page_trace_rate",
            "refuse_grounded_rate", "off_topic_safe_refuse"]
    lines = [
        "# V1 → V2 检索改进对比（同一 40 题，种子 42）",
        "",
        "V1：bge 向量粗筛 Top10；V2：粗筛 Top50 + 属地/范围/年份元数据加权 + bge-reranker-base 精排 Top10。",
        "全部本地运行，未调用在线模型。",
        "",
        "| 指标 | V1 基线 | V2 改进 | 变化 |",
        "|---|---:|---:|---:|",
    ]
    for k in keys:
        a, b = v1.get(k), summary.get(k)
        if a is None or b is None:
            continue
        lines.append(f"| {k} | {a:.3f} | {b:.3f} | {b-a:+.3f} |")
    lines += [
        "",
        "## 逐类型 Recall@10",
        "",
        "| 问题类型 | V1 | V2 | 变化 |",
        "|---|---:|---:|---:|",
    ]
    for t, v in summary["by_type"].items():
        a = v1["by_type"][t]["recall@10"]
        lines.append(f"| {t} | {a:.3f} | {v['recall@10']:.3f} | {v['recall@10']-a:+.3f} |")
    lines += ["", "## 尚存 badcase", ""]
    for r in [x for x in records if not x["hit10"]][:8]:
        lines.append(f"- **{r['case_id']}**：{r['question']} → 应命中 `{r['target_doc']}`，实际 `{r['top_docs']}`")
    IMPROVE_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")

    bad = [r for r in records if not r["hit10"]]
    md = [
        "# Bank RAG 40 题评测与 badcase 报告（V2：元数据加权 + 精排）",
        "",
        "全部本地运行（bge-small-zh-v1.5 + Milvus Lite + bge-reranker-base，2050 块全量底座）。",
        "",
        "| 指标 | 数值 |",
        "|---|---:|",
        f"| 文档级 Recall@10 | {summary['recall@10']:.3f} |",
        f"| 文档级 Recall@3 | {summary['recall@3']:.3f} |",
        f"| MRR@3 | {summary['mrr@3']:.3f} |",
        f"| 引用完整性 | {summary['cite_integrity']:.3f} |",
        f"| 页码溯源命中率 | {summary['page_trace_rate']:.3f} |",
        f"| 拒答依据召回率 | {summary['refuse_grounded_rate']:.3f} |",
        f"| 无关题安全拒答率 | {summary['off_topic_safe_refuse']:.3f}（精排<0.3 或 余弦<0.5且精排<0.7） |",
        "",
        f"## 未进 Top10 的 {len(bad)} 题",
        "",
    ]
    for r in bad[:10]:
        md.append(f"- **{r['case_id']} / {r['type']}**：{r['question']} → 应命中 `{r['target_doc']}`，"
                  f"实际 Top5 `{r['top_docs']}`，预期行为「{r['expected_behavior']}」")
    OUT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"\n改进对比 -> {IMPROVE_MD}")


if __name__ == "__main__":
    main()
