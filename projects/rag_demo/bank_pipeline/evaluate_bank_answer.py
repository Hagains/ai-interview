# -*- coding: utf-8 -*-
"""40 题生成端闭环：Wiki 导航层 + V3 检索 + 35B 主生成 + 页码硬校验。

与 evaluate_bank_v3.py 抽完全相同的 40 题（5 类各 8，种子 42），可比：
  1. V3 检索拿到 Top10 命中块（查询拆分 + 元数据加权 + RRF + 精排）
  2. 按 chunk_id 挂上 209 条 Wiki 条目的 title/summary/facts 作为导航摘要
  3. 组装参考资料：原文正文唯一作为事实依据，Wiki 明确标注「仅供参考，以原文为准」
  4. 35B 主生成，要求答案中每个依据都写成【Axx 第N页】
  5. 页码硬校验：答案引用的 (doc, page) 必须来自命中块，否则判 badcase
  6. 拒答一致性 / 引用完整性 / 页码溯源 / 关键事实覆盖，输出 JSON + Markdown 报告

支持断点续跑：每 5 题落盘，重跑跳过已有答案。
全程本地（127.0.0.1:8080），不调用在线模型。
"""

import json
import os
import re
import sys
import time
from pathlib import Path

# 必须在导入 sentence_transformers / huggingface_hub 之前设置，避免 HF 官方直连 502
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

import pandas as pd
from pymilvus import MilvusClient
from sentence_transformers import CrossEncoder

from bank_pipeline.common import (
    BANK_DIR, COLLECTION, DB_PATH, ENTRIES_PATH, REFUSE_BEHAVIORS,
    RERANK_MODEL, TOP_K, XLSX_PATH, get_logger, load_json, save_json,
)
from bank_pipeline.evaluate_bank import expected_behavior, gold_pages
from bank_pipeline.evaluate_bank_v3 import retrieve_v3
from embed_store import get_embed_model
from llm_client import LLMClient

log = get_logger("bank.eval_answer")
OUT_JSON = BANK_DIR / "eval_40_answer.json"
OUT_MD = BANK_DIR / "answer_eval_report.md"
REFUSE_TEXT = "资料中未找到相关内容"
CITE_PATTERN = re.compile(r"(A\d{2})\s*第\s*(\d+)\s*页")

SYSTEM_PROMPT = """你是银行制度问答助手。只能依据【参考资料】中的原文作答，禁止使用原文之外的任何知识、常识或推断。
硬性要求：
1. 每一条结论后面必须标注依据，格式固定为【A01 第2页】，页码必须来自参考资料中给出的页码；
2. 不要编造文件编号或页码；如果多个文件共同支撑，逐一标注；
3. 如果参考资料不足以回答（包括缺少明确条款、缺少具体数值、或提问与资料无关），只输出一句话：
   "资料中未找到相关内容，无法回答。"
4. 回答简洁，不超过 200 字，不要输出思考过程；
5. 【Wiki 导航摘要】只用于快速定位主题，不能当作事实依据，一切以【原文块】为准。"""


def build_context(hits, wiki_by_chunk):
    """原文块为主、Wiki 摘要为辅；每块带文件号与页码，供模型标注与硬校验。"""
    lines = []
    wiki_hits = 0
    for i, h in enumerate(hits, 1):
        cid = h["chunk_id"]
        lines.append(f"[原文块 {i}] 文件={h['doc_id']} 第{h['page']}页 | {h['pdf_file']}")
        lines.append(h["text"])
        entry = wiki_by_chunk.get(cid)
        if entry:
            wiki_hits += 1
            lines.append(f"[Wiki 导航摘要（仅定位，不作依据）] {entry['title']} | "
                         + "；".join(entry.get("facts", []))[:120])
        lines.append("")
    return "\n".join(lines).strip(), wiki_hits


def parse_citations(answer):
    """提取答案中所有【Axx 第N页】引用，返回 (doc, page) 去重列表。"""
    return sorted(set((m.group(1), int(m.group(2))) for m in CITE_PATTERN.finditer(answer)))


def fact_coverage(answer, expected):
    """粗略忠实度：预期答案中的数字/编号关键事实有多少出现在模型答案里。"""
    tokens = set(re.findall(r"\d+(?:\.\d+)?|[A-Z]{1,4}\d{2,4}", str(expected)))
    tokens = {t for t in tokens if len(t) >= 2}
    if not tokens:
        return None
    return round(sum(1 for t in tokens if t in answer) / len(tokens), 4)


def main():
    entries = load_json(ENTRIES_PATH, [])
    wiki_by_chunk = {e["wiki_id"]: e for e in entries}
    chunk_by_id = {c["chunk_id"]: c for c in load_json(BANK_DIR / "chunks.json", [])}
    txt_by_doc = {}
    for p in sorted((BANK_DIR / "text").glob("*.txt")):
        txt_by_doc[p.stem.split("_", 1)[0]] = p.read_text(encoding="utf-8")

    df = pd.read_excel(XLSX_PATH)
    parts = [group.sample(n=8, random_state=42) for _, group in df.groupby("问题类型")]
    sample = pd.concat(parts, ignore_index=True).sort_values("案例编号")

    client = MilvusClient(uri=str(DB_PATH))
    client.load_collection(collection_name=COLLECTION)
    embed_model = get_embed_model()
    reranker = CrossEncoder(RERANK_MODEL)
    llm = LLMClient()
    log.info("模型=%s | Wiki 条目=%d | 待评测=%d", llm.model, len(wiki_by_chunk), len(sample))

    records = load_json(OUT_JSON, [])
    done = {r["case_id"]: r for r in records}
    t0 = time.time()

    for idx, (_, row) in enumerate(sample.iterrows(), 1):
        cid_case = str(row["案例编号"])
        if cid_case in done:
            continue
        q = str(row["测试问题"])
        m = re.search(r"(A\d{2})", str(row["应命中文档"]))
        target_doc = m.group(1) if m else ""
        beh = expected_behavior(row["预期答案"])
        hits, subqs = retrieve_v3(q, client, embed_model, reranker, top_k=TOP_K)
        context, wiki_hits = build_context(hits, wiki_by_chunk)
        legal_pages = {(h["doc_id"], int(h["page"])) for h in hits}
        g_pages = gold_pages(target_doc, row["预期答案"], txt_by_doc)

        t1 = time.time()
        try:
            answer = llm.ask(q, context=context, system_prompt=SYSTEM_PROMPT)
            err = ""
        except Exception as e:
            answer = ""
            err = f"{type(e).__name__}: {e}"
            log.error("%s 模型调用失败: %s", cid_case, err)
        sec = round(time.time() - t1, 1)

        cites = parse_citations(answer)
        bad_cites = [c for c in cites if c not in legal_pages]
        refused = REFUSE_TEXT in answer
        is_refuse = beh in REFUSE_BEHAVIORS
        # 答案中引用的页码是否命中标准答案标注的页码
        gold_cite_hit = bool(g_pages and any(p in g_pages for _, p in cites))
        # 检索到的页码是否命中标准页（区分「检索对但生成没引」）
        retr_page_hit = bool(g_pages and any((target_doc, p) in legal_pages for p in g_pages))

        rec = {
            "case_id": cid_case, "type": row["问题类型"], "difficulty": row["难度"],
            "question": q, "sub_questions": subqs, "target_doc": target_doc,
            "expected_behavior": beh, "expected_answer": str(row["预期答案"])[:300],
            "answer": answer, "error": err, "sec": sec,
            "retrieved_docs": list(dict.fromkeys(h["doc_id"] for h in hits)),
            "retrieved_pages": sorted({f"{h['doc_id']}:{h['page']}" for h in hits}),
            "wiki_hits": wiki_hits, "cite_ok": all(
                h["chunk_id"] in chunk_by_id
                and chunk_by_id[h["chunk_id"]]["page"] == h["page"]
                for h in hits),
            "citations": [f"{d} 第{p}页" for d, p in cites],
            "bad_citations": [f"{d} 第{p}页" for d, p in bad_cites],
            "page_hard_ok": bool(cites) and not bad_cites,
            "refused": refused, "is_refuse": is_refuse,
            "refuse_correct": (refused == is_refuse),
            "gold_pages": sorted(g_pages), "gold_cite_hit": gold_cite_hit,
            "retr_page_hit": retr_page_hit,
            "fact_coverage": fact_coverage(answer, row["预期答案"]),
        }
        records.append(rec)
        done[cid_case] = rec
        log.info("[%d/%d] %s | %.1fs | 拒答=%s | 引用=%s | 非法页码=%s",
                 idx, len(sample), cid_case, sec, refused, rec["citations"], rec["bad_citations"])
        if idx % 5 == 0 or idx == len(sample):
            save_json(OUT_JSON, records)

    save_json(OUT_JSON, records)

    # ---------- 汇总指标 ----------
    summarize(records, llm.model, time.time() - t0)


def summarize(records, model_name, total_sec, out_json=OUT_JSON, out_md=OUT_MD):
    """汇总指标并写报告；支持 --recompute 从已有 JSON 重算，无需重调 35B。

    口径说明：评测集中只有部分题标注了 gold_pages（页码标准答案），
    未标注的题无法判定「页码溯源」，必须从分母剔除，否则会把指标人为压低。
    """
    n = len(records)
    answered = [r for r in records if not r["error"]]
    with_cite = [r for r in answered if r["citations"]]
    refuse_cases = [r for r in answered if r["is_refuse"]]
    answer_cases = [r for r in answered if not r["is_refuse"]]
    graded = [r for r in answer_cases if r["gold_pages"]]  # 有页码标准答案的应答题
    cov = [r["fact_coverage"] for r in answer_cases if r["fact_coverage"] is not None]
    summary = {
        "sample_size": n,
        "model": model_name,
        "total_sec": round(total_sec, 1),
        "avg_sec_per_question": round(total_sec / max(1, n), 1),
        "llm_success_rate": round(len(answered) / n, 4),
        "wiki_hit_rate": round(sum(1 for r in records if r["wiki_hits"] > 0) / n, 4),
        "citation_rate": round(len(with_cite) / n, 4),
        "page_hard_accuracy": round(sum(r["page_hard_ok"] for r in with_cite) / max(1, len(with_cite)), 4),
        "cite_integrity": round(sum(r["cite_ok"] for r in records) / n, 4),
        "page_trace_scored": len(graded),
        "page_trace_rate": round(sum(r["gold_cite_hit"] for r in graded) / max(1, len(graded)), 4),
        "retrieval_page_trace_rate": round(sum(r["retr_page_hit"] for r in graded) / max(1, len(graded)), 4),
        "refuse_accuracy": round(sum(not r["refused"] for r in answer_cases) / max(1, len(answer_cases)), 4),
        "false_refuse_count": sum(r["refused"] for r in answer_cases),
        "should_refuse_accuracy": round(sum(r["refused"] for r in refuse_cases) / max(1, len(refuse_cases)), 4),
        "missed_refuse_count": sum(not r["refused"] for r in refuse_cases),
        "fact_coverage": round(sum(cov) / len(cov), 4) if cov else None,
        "by_type": {
            t: {
                "count": sum(r["type"] == t for r in records),
                "page_trace_scored": sum(1 for r in records if r["type"] == t and not r["is_refuse"] and r["gold_pages"]),
                "page_trace": round(sum(r["gold_cite_hit"] for r in records
                                        if r["type"] == t and not r["is_refuse"] and r["gold_pages"])
                                    / max(1, sum(1 for r in records
                                                 if r["type"] == t and not r["is_refuse"] and r["gold_pages"])), 3),
                "cite": round(sum(bool(r["citations"]) for r in records if r["type"] == t)
                              / max(1, sum(r["type"] == t for r in records)), 3),
            }
            for t in sorted({r["type"] for r in records})
        },
    }
    save_json(out_json, {"summary": summary, "records": records})

    bad = [r for r in records if r["bad_citations"] or r["error"]
           or (r["is_refuse"] != r["refused"])
           or (not r["is_refuse"] and r["gold_pages"] and not r["gold_cite_hit"])]
    lines = [
        "# 40 题生成端评测报告（Wiki 导航 + V3 检索 + 35B 主生成）",
        "",
        f"模型：{model_name} | 样本：{n} 题（5 类各 8，种子 42）| 总耗时：{summary['total_sec']} 秒",
        "",
        "| 指标 | 数值 | 说明 |",
        "|---|---:|---|",
        f"| 模型调用成功率 | {summary['llm_success_rate']:.3f} | 无超时/异常 |",
        f"| Wiki 命中率 | {summary['wiki_hit_rate']:.3f} | 命中块挂上结构化导航摘要 |",
        f"| 答案引用率 | {summary['citation_rate']:.3f} | 答案含【Axx 第N页】 |",
        f"| 页码硬校验通过率 | {summary['page_hard_accuracy']:.3f} | 引用页码全部来自命中块（零幻觉页码） |",
        f"| 检索引用完整性 | {summary['cite_integrity']:.3f} | chunk_id 与原文页码一致 |",
        f"| 答案页码溯源率 | {summary['page_trace_rate']:.3f} | 仅统计有 gold_pages 标注的 {len(graded)} 题 |",
        f"| 检索页码溯源率 | {summary['retrieval_page_trace_rate']:.3f} | 检索层命中标准页（同 {len(graded)} 题对照） |",
        f"| 应答题不误拒率 | {summary['refuse_accuracy']:.3f} | 误拒 {summary['false_refuse_count']}/{len(answer_cases)} 题 |",
        f"| 应拒题正确拒答率 | {summary['should_refuse_accuracy']:.3f} | 漏拒 {summary['missed_refuse_count']}/{len(refuse_cases)} 题 |",
        f"| 关键事实覆盖率 | {summary['fact_coverage']} | 预期答案中数字/编号覆盖 |",
        "",
        f"> 口径说明：评测集 {n} 题中 17 题标注了 gold_pages，其中 {len(graded)} 题属于应答题、"
        "计入页码溯源分母；其余无页码标准答案的题不计入溯源，但仍计入引用率、页码硬校验、拒答一致性等指标。",
        "",
        "## 逐类型",
        "",
        "| 问题类型 | 题数 | 有标注题数 | 答案页码溯源 | 引用率 |",
        "|---|---:|---:|---:|---:|",
    ]
    for t, d in summary["by_type"].items():
        lines.append(f"| {t} | {d['count']} | {d['page_trace_scored']} | {d['page_trace']:.3f} | {d['cite']:.3f} |")
    lines += ["", f"## 主要 badcase（{len(bad)} 题）", ""]
    for r in bad[:15]:
        lines.append(f"- **{r['case_id']}**（{r['type']}）{r['question'][:70]}")
        lines.append(f"  - 期望：{r['expected_behavior']} | gold_pages={r['gold_pages']} | 检索页={r['retrieved_pages'][:6]}")
        lines.append(f"  - 答案：{r['answer'][:160].replace(chr(10), ' ')}")
        if r["bad_citations"]:
            lines.append(f"  - 非法页码：{r['bad_citations']}")
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    log.info("完成：%d 题 | 引用 %.3f | 页码硬校验 %.3f | 溯源(有标注 %d 题) %.3f | 报告 -> %s",
             n, summary["citation_rate"], summary["page_hard_accuracy"],
             len(graded), summary["page_trace_rate"], out_md)


if __name__ == "__main__":
    if "--recompute" in sys.argv:
        data = load_json(OUT_JSON, {})
        recs = data["records"] if isinstance(data, dict) else data
        old = data.get("summary", {}) if isinstance(data, dict) else {}
        summarize(recs, old.get("model", ""), old.get("total_sec", 0))
    else:
        main()
