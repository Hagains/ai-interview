# -*- coding: utf-8 -*-
"""Lint：Wiki 条目巡检（不调用大模型，纯规则，秒出结果）。

今天先落地两类最关键的规则：
1. 结构检查：缺字段、出处 chunk_id 反查不到原文块、wiki_id 重复
2. 事实核对：facts 里的事实必须能在对应原文块里找到，抓出模型编造的内容

以后扩到多库后，再加第三类「跨库矛盾」：同一实体在不同库说法不一致。

运行方式（在 rag_demo 目录执行）：
    E:/anaconda/envs/ai-app/python.exe -m wiki.lint
"""

import json
import re
import sys
from collections import Counter
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from wiki.schema import validate_entry

CHUNKS_PATH = BASE_DIR / "data" / "wiki_chunks.json"
ENTRIES_PATH = BASE_DIR / "data" / "wiki_entries.json"
REPORT_PATH = BASE_DIR / "data" / "lint_report.json"


def normalize(text):
    """归一化：去掉空白与标点，消除「编号：202300000001」和「编号 202300000001」这类格式差异。"""
    text = re.sub(r"\s+", "", text)  # 含半角空格、换行、全角空格
    return re.sub(r"[：:，,、；;。．.（）()\[\]【】\"'“”‘’—\-~～]", "", text)


def fact_supported(fact, source_text):
    """判断一条 fact 能否在原文里核对到。

    为什么不用整串精确匹配：模型会把原文概括成「标签：值」，还会改标点/连接词，
    例如原文「2026 年 11 月 6 日至 2027 年 5 月 20 日」→ fact「任务起止日期 2026年11月6日—2027年5月20日」，
    整串匹配会大量误报。改用两条规则：

    1. 数字硬核对：fact 里的数字串必须都出现在原文里（防编造学号、阈值、日期）
    2. 二元组覆盖率：归一化后切成 2 字滑窗，至少 30% 能在原文找到。
       阈值不能定太高：中文概括和翻译（如「STM32 微控制器」←「STM32 Microcontroller」、
       「《电子制作》2023年31卷19期」←「电子制作, 2023, 31(19)」）本来就会压低字面重合度，
       0.6 会把大量正确事实误判成幻觉；0.3 配合数字硬核对，既能容忍改写又能抓住凭空编造。
    """
    f, s = normalize(fact), normalize(source_text)
    # 规则 1：数字串（日期被拆成一段段数字，逐段核对）
    for num in re.findall(r"\d+", fact):
        if num not in s:
            return False, f"数字 {num} 在原文中不存在"
    # 规则 2：2-gram 覆盖率
    grams = [f[i:i + 2] for i in range(len(f) - 1)]
    coverage = sum(g in s for g in grams) / len(grams) if grams else 1.0
    if coverage < 0.3:
        return False, f"与原文重合度仅 {coverage:.0%}"
    return True, "ok"


def main():
    chunks = json.loads(CHUNKS_PATH.read_text(encoding="utf-8"))
    entries = json.loads(ENTRIES_PATH.read_text(encoding="utf-8"))

    # 原文块字典：chunk_id -> 正文，用来反查出处和核对 facts
    chunk_map = {c["chunk_id"]: c["text"] for c in chunks}
    id_counts = Counter(e.get("wiki_id") for e in entries)
    issues = []

    for e in entries:
        wid = e.get("wiki_id", "<?}")
        # 规则 1：结构与出处
        for problem in validate_entry(e, chunk_map):
            issues.append({"wiki_id": wid, "type": "结构", "detail": problem})

        # 规则 2：wiki_id 不能重复
        if id_counts[wid] > 1:
            issues.append({"wiki_id": wid, "type": "重复", "detail": "wiki_id 重复"})

        # 规则 3：facts 必须能在原文块里核对到，否则视为疑似幻觉
        source_text = "".join(chunk_map.get(cid, "") for cid in e.get("chunk_ids", []))
        for fact in e.get("facts", []):
            if not fact:
                continue
            ok, reason = fact_supported(fact, source_text)
            if not ok:
                issues.append({
                    "wiki_id": wid,
                    "type": "疑似幻觉",
                    "detail": f"{reason}：{fact}",
                })

    report = {
        "total_entries": len(entries),
        "passed_entries": len(entries) - len({i["wiki_id"] for i in issues}),
        "issue_count": len(issues),
        "issues": issues,
    }
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"共 {len(entries)} 条条目，发现 {len(issues)} 个问题 -> {REPORT_PATH}")
    for item in issues[:20]:
        print(f"  [{item['type']}] {item['wiki_id']}: {item['detail']}")
    if not issues:
        print("  全部通过，无结构问题、无疑似幻觉")


if __name__ == "__main__":
    main()
