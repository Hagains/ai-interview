# -*- coding: utf-8 -*-
"""Bank RAG 40 题评测 V3：查询拆分 + 多路 RRF 融合 + 元数据加权 + 精排。

V1：纯向量 Top10 -> Recall@10 0.750
V2：粗筛 Top50 + 元数据加权 + rerank Top10 -> Recall@10 0.800
V3（本脚本）针对 V2 残留的复合/多跳 badcase：
    1. 把复合问题按标点与疑问线索拆成 1~4 个子问题，并保留原问题作为一路
    2. 每路独立做「粗筛 Top30 + 元数据加权」，按 chunk_id 做 RRF 融合 (k=60)
    3. 融合 Top20 送 bge-reranker-base 精排 Top10
全程本地（bge + Milvus Lite + bge-reranker-base），不调在线模型、不调生成模型。

输出：eval_40_v3.json / badcase_report_v3.md / improvement_report.md（V1/V2/V3 三列）
"""

import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")

import pandas as pd
from pymilvus import MilvusClient
from sentence_transformers import CrossEncoder

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
from bank_pipeline.common import (
    BANK_DIR, CHUNKS_PATH, COLLECTION, DB_PATH, RERANK_CANDIDATES,
    RERANK_MODEL, RRF_K, REFUSE_BEHAVIORS, TOP_K, XLSX_PATH, meta_bonus,
)
from embed_store import get_embed_model
from bank_pipeline.evaluate_bank import expected_behavior, gold_pages

OUT_JSON = BANK_DIR / "eval_40_v3.json"
OUT_MD = BANK_DIR / "badcase_report_v3.md"
IMPROVE_MD = BANK_DIR / "improvement_report.md"

COARSE_K = 30  # V3 每路粗筛 30，与 V2 的 50 分开调参
QUESTION_CUES = ("什么", "多少", "几天", "几小时", "多久", "谁", "怎么", "哪", "是否",
                 "能不能", "可以吗", "一样吗", "吗", "哪些", "怎么办", "需不需要")


def split_question(q):
    """规则查询拆分：按分句标点切，保留含疑问线索的子句；原问题始终作为一路兜底。"""
    raw = re.split(r"[？?；;，,。]", str(q))
    subs = []
    for seg in raw:
        seg = seg.strip()
        if len(seg) >= 4 and any(cue in seg for cue in QUESTION_CUES):
            subs.append(seg)
    # 去重且最多 3 个子问题，避免噪声路过多
    uniq = list(dict.fromkeys(subs))[:3]
    return [q] + uniq if uniq else [q]


def rrf_fuse(routes, k=RRF_K):
    """多路 RRF：对每路排名按 1/(k+rank) 累加，同 chunk_id 分数叠加即互相背书。"""
    total = {}
    best = {}
    for items in routes:
        for rank, item in enumerate(items, start=1):
            cid = item["chunk_id"]
            total[cid] = total.get(cid, 0.0) + 1.0 / (k + rank)
            if cid not in best:
                best[cid] = item
    fused = []
    for cid, score in total.items():
        item = dict(best[cid])
        item["rrf_score"] = round(score, 6)
        fused.append(item)
    fused.sort(key=lambda x: x["rrf_score"], reverse=True)
    return fused


def retrieve_v3(question, client, model, reranker, top_k=TOP_K):
    subqs = split_question(question)
    routes = []
    for sq in subqs:
        q_vec = model.encode([sq], normalize_embeddings=True)[0]
        hits = client.search(
            collection_name=COLLECTION,
            data=[q_vec.tolist()],
            limit=COARSE_K,
            output_fields=["text", "source", "chunk_id", "doc_id", "pdf_file", "page", "page_index"],
            search_params={"metric_type": "COSINE", "params": {}},
        )[0]
        coarse = [{"score": round(h["distance"], 4), **h["entity"]} for h in hits]
        for c in coarse:
            c["meta_bonus"] = round(meta_bonus(sq, c), 4)
            c["weighted_score"] = round(c["score"] + c["meta_bonus"], 4)
        coarse.sort(key=lambda x: x["weighted_score"], reverse=True)
        routes.append(coarse[:RERANK_CANDIDATES])
    fused = rrf_fuse(routes)[:RERANK_CANDIDATES]
    if not fused:
        return [], subqs
    pairs = [(question, c["text"]) for c in fused]
    scores = reranker.predict(pairs)
    for c, s in zip(fused, scores):
        c["rerank_score"] = round(float(s), 4)
    fused.sort(key=lambda x: x["rerank_score"], reverse=True)
    return fused[:top_k], subqs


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
        hits, subqs = retrieve_v3(q, client, model, reranker)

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
            "question": q, "sub_questions": subqs, "target_doc": target_doc,
            "expected_behavior": beh, "hit10": hit10, "hit3": hit3, "rank": rank,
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
        hits, _ = retrieve_v3(q, client, model, reranker)
        off_topic.append({"question": q, "top_score": hits[0]["score"] if hits else 0.0,
                          "top_rerank": hits[0]["rerank_score"] if hits else 0.0,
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
    v2 = json.loads((BANK_DIR / "eval_40_v2.json").read_text(encoding="utf-8"))["summary"]
    keys = ["recall@10", "recall@3", "mrr@3", "cite_integrity", "page_trace_rate",
            "refuse_grounded_rate", "off_topic_safe_refuse"]
    lines = [
        "# V1 → V2 → V3 检索改进对比（同一 40 题，种子 42）",
        "",
        "- V1：bge 向量粗筛 Top10",
        "- V2：粗筛 Top50 + 属地/范围/年份元数据加权 + bge-reranker-base 精排 Top10",
        "- V3：规则查询拆分 + 多路 RRF 融合 (k=60) + 元数据加权 + 精排 Top10",
        "",
        "全部本地运行，未调用在线模型。",
        "",
        "| 指标 | V1 基线 | V2 加权+精排 | V3 拆分+RRF |",
        "|---|---:|---:|---:|",
    ]
    for k in keys:
        a, b, c = v1.get(k), v2.get(k), summary.get(k)
        if a is None or b is None or c is None:
            continue
        lines.append(f"| {k} | {a:.3f} | {b:.3f} ({b-a:+.3f}) | {c:.3f} ({c-a:+.3f}) |")
    lines += ["", "## 逐类型 Recall@10", "", "| 问题类型 | V1 | V2 | V3 |", "|---|---:|---:|---:|"]
    for t, v in summary["by_type"].items():
        lines.append(f"| {t} | {v1['by_type'][t]['recall@10']:.3f} | "
                     f"{v2['by_type'][t]['recall@10']:.3f} | {v['recall@10']:.3f} |")
    lines += ["", "## 尚存 badcase", ""]
    for r in [x for x in records if not x["hit10"]][:8]:
        lines.append(f"- **{r['case_id']}**：{r['question']} → 应命中 `{r['target_doc']}`，实际 `{r['top_docs']}`")
    IMPROVE_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")

    bad = [r for r in records if not r["hit10"]]
    md = [
        "# Bank RAG 40 题评测与 badcase 报告（V3：查询拆分 + RRF）",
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
        f"| 无关题安全拒答率 | {summary['off_topic_safe_refuse']:.3f} |",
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
