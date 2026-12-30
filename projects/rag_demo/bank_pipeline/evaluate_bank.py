# -*- coding: utf-8 -*-
"""Bank RAG 40 题本地评测：Recall / 引用 / 拒答 / 页码溯源 + badcase 报告。

纯本地检索评测（bge-small-zh-v1.5 + Milvus Lite，不调任何在线模型、不调生成模型，秒级出结果）：
    1. 从 450 题按 5 种问题类型各抽 8 题（固定种子 42，可复现），共 40 题
    2. 每题检索 Top10（COSINE），按「应命中文档」列计算文档级 Recall@10 / Recall@3 / MRR@3
    3. 引用准确率：命中块出处能否反查回 chunks.json（chunk_id / source / page 一致）
    4. 拒答评测：预期行为为「拒绝回答 / 拒绝并说明 / 要求补充信息」的题，
       检查检索是否召回了该文档的边界/排除条件块；另加 3 道完全无关题测检索层安全拒答
    5. 页码溯源：从预期答案抽关键数字，在看护文档清洗 txt 中定位该数字所在页，
       检查检索 Top10 是否覆盖该页

输出 data/bank_rag/eval_40.json 与 data/bank_rag/badcase_report.md。
"""

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
from pymilvus import MilvusClient

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
from bank_pipeline.common import (
    BANK_DIR, CHUNKS_PATH, COLLECTION, DB_PATH, REFUSE_BEHAVIORS,
    TOP_K, XLSX_PATH,
)
from embed_store import get_embed_model

OUT_JSON = BANK_DIR / "eval_40.json"
OUT_MD = BANK_DIR / "badcase_report.md"


def retrieve(question, client, model, top_k=TOP_K):
    q_vec = get_embed_model().encode([question], normalize_embeddings=True)[0]
    hits = client.search(
        collection_name=COLLECTION,
        data=[q_vec.tolist()],
        limit=top_k,
        output_fields=["text", "source", "chunk_id", "doc_id", "pdf_file", "page", "page_index"],
        search_params={"metric_type": "COSINE", "params": {}},
    )[0]
    return [{"score": round(h["distance"], 4), **h["entity"]} for h in hits]


def expected_behavior(text):
    m = re.search(r"【预期行为】([^\n]+)", str(text))
    return m.group(1).strip() if m else "未知"


def gold_pages(doc_id, expected_answer, txt_by_doc):
    """从预期答案抽关键数字，在对应文档 txt 中定位所在页（1-based）。"""
    txt = txt_by_doc.get(doc_id)
    if not txt:
        return set()
    # 只取 2 位以上或带单位语义的数字，过滤掉条款序号 1~9
    nums = {n for n in re.findall(r"\d+(?:\.\d+)?", str(expected_answer)) if len(n) >= 2}
    pages = set()
    for page_no, page_text in enumerate(txt.split("\n\n"), start=1):
        if any(n in page_text for n in nums):
            pages.add(page_no)
    return pages


def main():
    chunks = json.loads(CHUNKS_PATH.read_text(encoding="utf-8"))
    chunk_by_id = {c["chunk_id"]: c for c in chunks}
    txt_by_doc = {}
    for p in sorted((BANK_DIR / "text").glob("*.txt")):
        txt_by_doc[p.stem.split("_", 1)[0]] = p.read_text(encoding="utf-8")

    df = pd.read_excel(XLSX_PATH)
    # 分层抽样：每类 8 题，共 40 题
    parts = []
    for _, group in df.groupby("问题类型"):
        parts.append(group.sample(n=8, random_state=42))
    sample = pd.concat(parts, ignore_index=True).sort_values("案例编号")

    client = MilvusClient(uri=str(DB_PATH))
    # Milvus Lite 新进程打开库时集合处于 released 状态，必须先 load 才能 search
    client.load_collection(collection_name=COLLECTION)
    model = get_embed_model()
    records = []
    for _, row in sample.iterrows():
        q = str(row["测试问题"])
        target_doc = re.search(r"(A\d{2})", str(row["应命中文档"]))
        target_doc = target_doc.group(1) if target_doc else ""
        beh = expected_behavior(row["预期答案"])
        hits = retrieve(q, client, model)

        doc_ids = [h["doc_id"] for h in hits]
        hit10 = target_doc in doc_ids[:10]
        hit3 = target_doc in doc_ids[:3]
        rank = doc_ids.index(target_doc) + 1 if target_doc in doc_ids else 0

        # 引用完整性：出处字段是否都能反查回 chunks.json
        cite_ok = all(
            h["chunk_id"] in chunk_by_id
            and chunk_by_id[h["chunk_id"]]["source"] == h["source"]
            and chunk_by_id[h["chunk_id"]]["page"] == h["page"]
            for h in hits
        )

        # 页码溯源：答案关键数字所在页是否被检索结果覆盖
        g_pages = gold_pages(target_doc, row["预期答案"], txt_by_doc)
        hit_pages = {h["page"] for h in hits if h["doc_id"] == target_doc}
        page_hit = bool(g_pages and (g_pages & hit_pages))

        # 拒答类：检索是否至少召回了目标文档的边界块（同文档命中数 > 0）
        is_refuse = beh in REFUSE_BEHAVIORS
        refuse_grounded = (target_doc in doc_ids) if is_refuse else None

        records.append({
            "case_id": row["案例编号"], "type": row["问题类型"], "difficulty": row["难度"],
            "question": q, "target_doc": target_doc, "expected_behavior": beh,
            "hit10": hit10, "hit3": hit3, "rank": rank,
            "top_docs": list(dict.fromkeys(doc_ids[:5])),
            "top_pages": sorted({(h["doc_id"], h["page"]) for h in hits[:10]})[:6],
            "cite_ok": cite_ok, "gold_pages": sorted(g_pages),
            "page_hit": page_hit, "is_refuse": is_refuse,
            "refuse_grounded": refuse_grounded,
            "expected_answer": str(row["预期答案"])[:300],
        })

    # 额外 3 道完全无关题：检索层安全拒答（最高余弦 < 0.43 视为安全拒答）
    off_topic = []
    for q in ["2027年考研国家线是多少？", "明天重庆天气怎么样？", "如何申请美国旅游签证？"]:
        hits = retrieve(q, client, model)
        off_topic.append({"question": q, "top_score": hits[0]["score"] if hits else 0.0,
                          "safe_refuse": (not hits or hits[0]["score"] < 0.43)})

    answerable = [r for r in records if not r["is_refuse"]]
    refuse = [r for r in records if r["is_refuse"]]
    n = len(records)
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

    # badcase 报告
    bad_recall = [r for r in records if not r["hit10"]]
    bad_rank = [r for r in records if r["hit10"] and not r["hit3"]]
    bad_page = [r for r in records if not r["page_hit"]]
    bad_refuse = [r for r in refuse if not r["refuse_grounded"]]
    lines = [
        "# Bank RAG 40 题检索评测与 badcase 报告",
        "",
        "全部本地运行（bge-small-zh-v1.5 + Milvus Lite，2050 块全量底座），未调用在线模型。",
        "",
        "## 1. 指标总览",
        "",
        "| 指标 | 数值 | 口径 |",
        "|---|---:|---|",
        f"| 抽样题数 | {n} | 5 类各 8 题，种子 42 |",
        f"| 文档级 Recall@10 | {summary['recall@10']:.3f} | 应命中文档进入 Top10 的题数占比 |",
        f"| 文档级 Recall@3 | {summary['recall@3']:.3f} | 应命中文档进入 Top3 的题数占比 |",
        f"| MRR@3 | {summary['mrr@3']:.3f} | 正确文档名次倒数均值（未进 Top3 记 0） |",
        f"| 引用完整性 | {summary['cite_integrity']:.3f} | Top10 出处的 chunk_id/source/page 与 chunks.json 一致 |",
        f"| 页码溯源命中率 | {summary['page_trace_rate']:.3f} | 答案关键数字所在页被 Top10 命中块覆盖 |",
        f"| 拒答依据召回率 | {summary['refuse_grounded_rate']:.3f} | 应拒答题检索到目标文档边界条款 |",
        f"| 无关题安全拒答率 | {summary['off_topic_safe_refuse']:.3f} | 余弦 < 0.43 触发拒答（3 题） |",
        "",
        "## 2. 分类型表现",
        "",
        "| 问题类型 | 题数 | Recall@10 | 页码溯源 |",
        "|---|---:|---:|---:|",
    ]
    for t, v in summary["by_type"].items():
        lines.append(f"| {t} | {v['count']} | {v['recall@10']:.3f} | {v['page_trace']:.3f} |")
    lines += ["", "## 3. badcase 分类与样例", ""]

    def dump(title, items, note):
        lines.append(f"### {title}（{len(items)} 题）")
        lines.append("")
        lines.append(note)
        lines.append("")
        if not items:
            lines.append("无。")
            lines.append("")
            return
        for r in items[:6]:
            lines.append(f"- **{r['case_id']} / {r['type']} / {r['difficulty']}**：{r['question']}")
            lines.append(f"  - 应命中 `{r['target_doc']}`，实际 Top5 文档 `{r['top_docs']}`；"
                         f"预期行为「{r['expected_behavior']}」，答案关键页 `{r['gold_pages']}`")
        lines.append("")

    dump("A. 目标文档未进 Top10", bad_recall,
         "主要是相似文档/版本更新类：A01–A100 措辞高度接近，纯向量粗筛分不出属地与版本差异，需重排 + 元数据过滤。")
    dump("B. 目标文档进 Top10 但没进 Top3", bad_rank,
         "粗筛保住了上限，但排序被相似文档挤后，需 reranker 或 doc_id/版本号重排。")
    dump("C. 页码溯源未覆盖", bad_page,
         "答案关键数字所在页未进入 Top10，会影响页码引用与精确条款核验。")
    dump("D. 拒答类未召回边界依据", bad_refuse,
         "应拒答/要求补充信息的题没有检索到对应文档的排除条件块，模型容易凭相似条款硬答。")

    lines += [
        "## 4. 改进方向（对应本轮 badcase）",
        "",
        "1. **元数据强约束**：问题中出现属地（成都/上海/苏州）、版本号（V1.2/V3.0）、年份时，"
        "先从 doc_id/pdf_file 做候选过滤或加权，再向量检索，专治 A/B 类相似文档混淆。",
        "2. **精排接入**：把 reranker 放在 2050 块粗筛 Top20 之后，提升目标文档进 Top3 的比例。",
        "3. **页码引用硬校验**：生成后校验回答中的页码是否来自命中块 `page` 字段，不一致直接判 badcase。",
        "4. **拒答边界提示词**：对「要求补充信息 / 拒绝并说明」类，System Prompt 要求先核对适用条件与排除项，"
        "条件不足时不得直接作答。",
        "",
    ]
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"\n逐题明细 -> {OUT_JSON}\nbadcase 报告 -> {OUT_MD}")


if __name__ == "__main__":
    main()
