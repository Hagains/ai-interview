# -*- coding: utf-8 -*-
"""LLM Wiki 条目 Schema 与校验规则。

Wiki 和普通 RAG 切片的区别：切片是原文照搬，Wiki 条目是「编译后的结构化知识」。
为了防止 LLM 编译出错后把错误当事实继续扩散（幻觉回写闭环），必须硬性规定：
    每条条目都能凭 source / chunk_ids 反查到原文块，facts 里的事实也要能在原文找到。
"""

from datetime import date

# 每条 Wiki 条目必须有的字段，缺一个就算不合格
REQUIRED_FIELDS = [
    "wiki_id",     # 全局唯一编号，直接用来源块号，如 文档A.txt#0
    "title",       # 条目短标题
    "kb_id",       # 所属知识库，如 kb_task / kb_report
    "summary",     # 一两句概述，只能来自原文
    "facts",       # 关键事实列表（数字、型号、结论），必须能在原文块里核对
    "source",      # 来源文件名，如 文档A.txt
    "chunk_ids",   # 反查原文块的编号列表，如 ["文档A.txt#0"]
    "updated_at",  # 编译日期
    "status",      # active / needs_review
]


def validate_entry(entry, valid_chunk_ids=None):
    """检查一条 Wiki 条目是否合格，返回问题列表（空列表 = 通过）。"""
    problems = []

    # 规则 1：必填字段一个都不能少，且不能是空值
    # 例外：facts 允许空列表 []——原文块没有实质信息时按提示词要求留空，属于合法状态
    for field in REQUIRED_FIELDS:
        if field not in entry or entry[field] in (None, "", []):
            if field == "facts" and isinstance(entry.get("facts"), list):
                continue
            problems.append(f"缺字段或空值：{field}")

    # 规则 2：facts 必须是字符串列表，不能是模型吐出来的一整句话
    facts = entry.get("facts")
    if facts is not None:
        if not isinstance(facts, list) or not all(isinstance(x, str) for x in facts):
            problems.append("facts 必须是字符串列表")

    # 规则 3：出处必须能反查到真实存在的原文块（防幻觉的核心闸门）
    chunk_ids = entry.get("chunk_ids")
    if chunk_ids is not None and valid_chunk_ids is not None:
        if not isinstance(chunk_ids, list):
            problems.append("chunk_ids 必须是列表")
        else:
            for cid in chunk_ids:
                if cid not in valid_chunk_ids:
                    problems.append(f"出处反查不到原文块：{cid}")

    return problems


def make_entry(chunk_id, title, kb_id, summary, facts, source, chunk_ids):
    """按统一 Schema 组装一条条目，避免手写时漏字段。"""
    return {
        "wiki_id": chunk_id,  # 全局唯一，直接复用原文块号
        "title": title,
        "kb_id": kb_id,
        "summary": summary,
        "facts": facts,
        "source": source,
        "chunk_ids": chunk_ids,
        "updated_at": str(date.today()),
        "status": "active",
    }
