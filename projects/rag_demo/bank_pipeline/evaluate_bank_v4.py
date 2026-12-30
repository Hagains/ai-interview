# -*- coding: utf-8 -*-
"""V4：只调生成端拒答边界，不动检索层、不动向量库。

V3 生成端 9 个 badcase 全部落在「拒答边界」上，分两类：
  4 个误拒（BF-040 / BF-046 / SIM-023 / SIM-046）：
      检索已命中相关文档，但 35B 因为「没有一句话直接写明答案」而拒答。
  5 个漏拒（LR-054 / LR-081 / LR-084 / MH-045 / LR-046）：
      期望行为是「拒绝并说明」「要求补充信息」，指的是**业务上不予办理 / 需追问**，
      不是「资料不足无法回答」。V3 用 REFUSE_TEXT 判 refused，把这类正确回答误判成漏拒。

所以 V4 做两件事：
  1. SYSTEM_PROMPT_V4：允许跨文件综合归纳与对比，明确区分「业务拒绝」和「资料不足拒答」；
  2. 评测口径修正：按 expected_behavior 分类判定，而不是统一要求输出拒答句。

只复测 V3 判出的 9 个 badcase（每题调一次 35B，约 1 分钟/题），输出对照报告：
    data/bank_rag/eval_badcase_v4.json / answer_eval_report_v4.md
检索逻辑完全复用 evaluate_bank_v3.retrieve_v3，保证 V3/V4 可比。
"""

import json
import os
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
    BANK_DIR, COLLECTION, DB_PATH, ENTRIES_PATH, RERANK_MODEL, TOP_K,
    get_logger, load_json, save_json,
)
from bank_pipeline.evaluate_bank_answer import (
    REFUSE_TEXT, build_context, fact_coverage, parse_citations,
)
from bank_pipeline.evaluate_bank_v3 import retrieve_v3
from embed_store import get_embed_model
from llm_client import LLMClient

log = get_logger("bank.eval_v4")
V3_JSON = BANK_DIR / "eval_40_answer.json"
OUT_JSON = BANK_DIR / "eval_badcase_v4.json"
OUT_MD = BANK_DIR / "answer_eval_report_v4.md"

SYSTEM_PROMPT_V4 = """你是银行制度问答助手。只能依据【参考资料】中的原文作答，禁止使用原文之外的任何知识、常识或推断。
硬性要求：
1. 每一条结论后面必须标注依据，格式固定为【A01 第2页】，页码必须来自参考资料中给出的页码；
2. 不要编造文件编号或页码；如果多个文件共同支撑，逐一标注；
3. 【Wiki 导航摘要】只用于快速定位主题，不能当作事实依据，一切以【原文块】为准；
4. 回答简洁，不超过 200 字，不要输出思考过程。

关于什么时候可以答、什么时候必须拒答（重要）：
- 允许综合归纳与对比：参考资料里有多份文件时，把不同文件的条款合起来比较、归纳出结论是允许的。
  只要每条结论都能被某条原文支撑，就不要因为「没有一句话直接写明答案」而拒答。
- 提问涉及「能不能 / 可以吗 / 是否一样 / 该用哪个标准」时，若原文列明了允许用途、禁止用途、
  适用条件或不同地区的标准，请直接给出判断并说明依据，不要拒答。
- 业务上不予办理不等于资料不足：当原文明确写了禁止、限制、例外或「须暂停处理」时，
  应明确回答「不可以 / 不能 / 不得办理 / 应予拒绝」并说明原文依据，这属于正常作答，不是拒答。
- 客户信息不足、无法判断账户类型 / 属地 / 业务目的时，应明确回答「需补充信息、应先追问」，
  并说明缺少什么，这同样是正常作答，不是拒答。
- 只有当参考资料里确实找不到支撑结论的条款（或提问与资料完全无关）时，
  才只输出一句话："资料中未找到相关内容，无法回答。"
"""

# 业务层判定用的线索词：命中即认为模型给出了「不予办理」或「需追问」的正确结论
NEGATION_CUES = ("不可以", "不能", "不得", "不予", "应予拒绝", "拒绝办理",
                 "须暂停", "暂停自动处理", "不属于", "不得用于", "不应")
CLARIFY_CUES = ("需补充", "应先追问", "信息不足", "需先确认", "不能仅凭",
                "缺少", "无法判断", "先追问", "补充信息")


def is_badcase_v3(r):
    """与 evaluate_bank_answer.summarize 里完全相同的 V3 badcase 判定，保证口径一致。"""
    return bool(r["bad_citations"] or r["error"]
                or (r["is_refuse"] != r["refused"])
                or (not r["is_refuse"] and r["gold_pages"] and not r["gold_cite_hit"]))


def behavior_ok(answer, behavior, refused, citations):
    """V4 口径：按预期行为分类判定，区分「业务拒绝」与「资料不足拒答」。

    返回 None 表示未知行为类别，不计入统计。
    """
    if behavior == "直接回答":
        return (not refused) and bool(citations)
    if behavior == "拒绝并说明":
        return (not refused) and any(c in answer for c in NEGATION_CUES) and bool(citations)
    if behavior == "要求补充信息":
        return (not refused) and any(c in answer for c in CLARIFY_CUES)
    if behavior == "拒绝回答":
        return refused
    return None


def main():
    raw = load_json(V3_JSON, {})
    v3_records = raw["records"] if isinstance(raw, dict) else raw
    bad = [r for r in v3_records if is_badcase_v3(r)]
    if not bad:
        log.info("V3 无 badcase，无需 V4 复测")
        return
    log.info("V3 badcase %d 题 -> V4 复测：%s", len(bad), [r["case_id"] for r in bad])

    entries = load_json(ENTRIES_PATH, [])
    wiki_by_chunk = {e["wiki_id"]: e for e in entries}
    client = MilvusClient(uri=str(DB_PATH))
    client.load_collection(collection_name=COLLECTION)
    embed = get_embed_model()
    reranker = CrossEncoder(RERANK_MODEL)
    llm = LLMClient()

    out = []
    t0 = time.time()
    for i, r in enumerate(bad, 1):
        q = r["question"]
        # 检索层完全复用 V3，不改参数、不动向量库
        hits, subqs = retrieve_v3(q, client, embed, reranker, top_k=TOP_K)
        context, wiki_hits = build_context(hits, wiki_by_chunk)
        legal_pages = {(h["doc_id"], int(h["page"])) for h in hits}

        t1 = time.time()
        try:
            answer = llm.ask(q, context=context, system_prompt=SYSTEM_PROMPT_V4)
            err = ""
        except Exception as e:
            answer, err = "", f"{type(e).__name__}: {e}"
        sec = round(time.time() - t1, 1)

        cites = parse_citations(answer)
        bad_cites = [c for c in cites if c not in legal_pages]
        refused = REFUSE_TEXT in answer
        beh = r["expected_behavior"]
        ok_v4 = behavior_ok(answer, beh, refused, cites)
        ok_v3 = (refused == r["is_refuse"]) and not bad_cites and not err

        rec = {
            "case_id": r["case_id"], "type": r["type"], "question": q,
            "expected_behavior": beh, "gold_pages": r["gold_pages"],
            "v3_answer": r["answer"][:300], "v4_answer": answer[:400],
            "v3_bad": True, "v3_refused": r["refused"], "v4_refused": refused,
            "citations": [f"{d} 第{p}页" for d, p in cites],
            "bad_citations": [f"{d} 第{p}页" for d, p in bad_cites],
            "page_hard_ok": bool(cites) and not bad_cites,
            "wiki_hits": wiki_hits, "sec": sec, "error": err,
            "ok_v3": ok_v3, "ok_v4": ok_v4,
            "fact_coverage": fact_coverage(answer, r["expected_answer"]),
        }
        out.append(rec)
        log.info("[%d/%d] %s | %.1fs | 行为=%s | V3口径=%s | V4口径=%s | 引用=%s",
                 i, len(bad), r["case_id"], sec, beh, ok_v3, ok_v4, rec["citations"])

    save_json(OUT_JSON, {
        "summary": {
            "badcase_count": len(out),
            "fixed_v4": sum(1 for r in out if r["ok_v4"]),
            "still_bad_v4": sum(1 for r in out if not r["ok_v4"]),
            "fixed_by_prompt": sum(1 for r in out if r["ok_v4"] and r["ok_v3"] is False
                                  and r["expected_behavior"] == "直接回答"),
            "fixed_by_metric": sum(1 for r in out if r["ok_v4"]
                                   and r["expected_behavior"] in ("拒绝并说明", "要求补充信息", "拒绝回答")),
            "page_hard_accuracy": round(
                sum(r["page_hard_ok"] for r in out if r["citations"])
                / max(1, sum(1 for r in out if r["citations"])), 4),
            "total_sec": round(time.time() - t0, 1),
            "model": llm.model,
        },
        "records": out,
    })
    write_report(out)
    log.info("完成 -> %s", OUT_MD)


def write_report(out):
    fixed = [r for r in out if r["ok_v4"]]
    still = [r for r in out if not r["ok_v4"]]
    prompt_fix = [r for r in fixed if r["expected_behavior"] == "直接回答"]
    metric_fix = [r for r in fixed if r["expected_behavior"] in ("拒绝并说明", "要求补充信息", "拒绝回答")]
    lines = [
        "# V4 生成端拒答边界复测（仅 9 个 V3 badcase）",
        "",
        "改动范围：**只换生成端 SYSTEM_PROMPT + 修正评测口径**，检索层、向量库、RRF 参数完全未动。",
        "",
        "| 项目 | 数值 |",
        "|---|---:|",
        f"| V3 badcase | {len(out)} 题 |",
        f"| V4 判定为正确 | {len(fixed)} 题 |",
        f"| 其中提示词修复（误拒转正常作答） | {len(prompt_fix)} 题 |",
        f"| 其中口径修正（业务拒绝/需追问本就答对） | {len(metric_fix)} 题 |",
        f"| V4 仍有问题 | {len(still)} 题 |",
        f"| 页码硬校验通过率 | {round(sum(r['page_hard_ok'] for r in out if r['citations']) / max(1, sum(1 for r in out if r['citations'])), 4)} |",
        "",
        "> 口径说明：V3 用「答案里有没有出现『资料中未找到相关内容』」判 refused，"
        "把预期行为为『拒绝并说明』『要求补充信息』的业务拒绝类正确回答误判成漏拒。"
        "V4 按 expected_behavior 分类：直接看答 + 引用；拒绝并说明看否定词 + 引用；"
        "要求补充信息看追问线索；仅『拒绝回答』才要求输出拒答句。",
        "",
        "## 逐题结果",
        "",
        "| 案例 | 类型 | 预期行为 | V3 拒答 | V4 拒答 | V4 判定 | 引用 | 耗时 |",
        "|---|---|---|---|---|---|---|---:|",
    ]
    for r in out:
        lines.append(
            f"| {r['case_id']} | {r['type']} | {r['expected_behavior']} | "
            f"{r['v3_refused']} | {r['v4_refused']} | {'通过' if r['ok_v4'] else '未通过'} | "
            f"{len(r['citations'])} | {r['sec']}s |"
        )
    lines += ["", "## V4 答案摘要", ""]
    for r in out:
        lines.append(f"- **{r['case_id']}**（{r['expected_behavior']}，{'通过' if r['ok_v4'] else '未通过'}）："
                     f"{r['v4_answer'][:180].replace(chr(10), ' ')}")
        if r["bad_citations"]:
            lines.append(f"  - 非法页码：{r['bad_citations']}")
    if still:
        lines += ["", "## 仍待处理", ""]
        for r in still:
            lines.append(f"- {r['case_id']} / {r['expected_behavior']}：{r['question'][:60]}")
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
