# -*- coding: utf-8 -*-
"""挑选代表性 Wiki 编译子集（默认 200 块，落在 150~300 区间）。

分层策略，保证覆盖面与评测相关性：
    1. 第 1 层：100 个 doc_id 各选 1 块（page 1 信息密度最高）
    2. 第 2 层：100 个 doc_id 各再选 1 块（page 2/3，保证页覆盖） -> 200 块
    3. target > 200 时按 450 题「应命中文档」引用频次给高频文档补第 3 块起
    4. target < 200 时按 doc_id 轮流截断，仍保持页覆盖
    5. 同页同条件下优先含数字/制度编号/版本/限额的信息密度高块

输出 data/bank_rag/subset_chunk_ids.json。
"""

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
CHUNKS_PATH = BASE_DIR / "data" / "bank_rag" / "chunks.json"
XLSX_PATH = BASE_DIR / "data" / "bank_rag_benchmark" / "bank-rag-benchmark-test-cases.xlsx"
OUT_PATH = BASE_DIR / "data" / "bank_rag" / "subset_chunk_ids.json"

INFO_PATTERN = re.compile(r"\d|版本|限额|审批|生效|失效|排除|适用范围|不得|优先|有效")


def info_score(text):
    return len(INFO_PATTERN.findall(text))


def best(pool, exclude):
    """从候选池里挑信息密度最高、页内靠前的一块。"""
    cand = [c for c in pool if c["chunk_id"] not in exclude]
    if not cand:
        return None
    return sorted(cand, key=lambda c: (-info_score(c["text"]), c["page_index"]))[0]


def main():
    parser = argparse.ArgumentParser(description="挑选代表性 Wiki 编译子集")
    parser.add_argument("--target", type=int, default=200, help="目标块数，建议 150~300")
    args = parser.parse_args()

    chunks = json.loads(CHUNKS_PATH.read_text(encoding="utf-8"))
    df = pd.read_excel(XLSX_PATH)
    hit_counter = Counter()
    for val in df["应命中文档"].dropna():
        m = re.search(r"(A\d{2})", str(val))
        if m:
            hit_counter[m.group(1)] += 1

    by_doc = defaultdict(list)
    for c in chunks:
        by_doc[c["doc_id"]].append(c)

    selected = {}

    def add(c):
        if c is not None:
            selected[c["chunk_id"]] = c

    # 第 1 层：每个 doc 的 page 1 取 1 块
    for doc_id in sorted(by_doc):
        p1 = [c for c in by_doc[doc_id] if c["page"] == 1]
        add(best(p1, selected))

    # 第 2 层：每个 doc 的 page 2/3 取 1 块，保证跨页覆盖
    for doc_id in sorted(by_doc):
        p23 = [c for c in by_doc[doc_id] if c["page"] >= 2]
        add(best(p23, selected))

    # 第 3 层：按测试题引用频次降序，给高频文档补第 3 块起
    rank = sorted(by_doc, key=lambda d: (-hit_counter.get(d, 0), d))
    while len(selected) < args.target:
        progressed = False
        for doc_id in rank:
            if len(selected) >= args.target:
                break
            before = len(selected)
            add(best(by_doc[doc_id], selected))
            if len(selected) > before:
                progressed = True
        if not progressed:
            break

    # target < 200 时按 doc_id 轮流截断，避免只留前 N 个文档
    if len(selected) > args.target:
        by_doc_sel = defaultdict(list)
        for c in selected.values():
            by_doc_sel[c["doc_id"]].append(c)
        for d in by_doc_sel:
            by_doc_sel[d].sort(key=lambda c: (c["page"], c["page_index"]))
        keep = {}
        idx = 0
        while len(keep) < args.target:
            for d in sorted(by_doc_sel):
                if idx < len(by_doc_sel[d]) and len(keep) < args.target:
                    c = by_doc_sel[d][idx]
                    keep[c["chunk_id"]] = c
            idx += 1
        selected = keep

    ids = sorted(selected.keys())
    OUT_PATH.write_text(json.dumps(ids, ensure_ascii=False, indent=2), encoding="utf-8")

    sel = [selected[i] for i in ids]
    docs = set(c["doc_id"] for c in sel)
    pages = Counter(c["page"] for c in sel)
    per_doc = Counter(c["doc_id"] for c in sel)
    print(f"选中 {len(ids)} 块 -> {OUT_PATH}")
    print(f"覆盖 doc_id: {len(docs)}/100 | 页分布: {dict(pages)}")
    print(f"测试题高频文档覆盖: {sum(1 for d in hit_counter if d in docs)}/{len(hit_counter)}")
    print(f"每文档块数 min/avg/max: {min(per_doc.values())}/{round(len(sel)/len(docs),1)}/{max(per_doc.values())}")


if __name__ == "__main__":
    main()
