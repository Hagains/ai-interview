# -*- coding: utf-8 -*-
"""Ingest：把真实文档编译成带出处的 LLM Wiki 条目。

流程（按执行顺序）：
    1. 读 data/raw_real/*.txt（由 wiki/parse_docx.py 从真实 .docx 抽出来的）
    2. 用 chunker.split_text 切成 150 字 / 重叠 30 字的块，存 data/wiki_chunks.json
    3. 逐块调用本地 Qwen，让它只依据这一块原文抽结构化条目
    4. 校验条目（出处必须能反查到 chunk_id），存 data/wiki_entries.json

运行方式（在 rag_demo 目录执行，需先启动本地模型服务）：
    E:/anaconda/envs/ai-app/python.exe -m wiki.ingest --limit 3
    E:/anaconda/envs/ai-app/python.exe -m wiki.ingest --dry-run   # 只切块，不调模型
"""

import argparse  # 标准库：解析命令行参数，如 --limit 3
import json
import re
import sys
from datetime import date
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

import chunker          # 复用 Step1 写好的切分函数，不重复造轮子
import llm_client       # 复用本地 Qwen 客户端
from wiki.parse_docx import FILE_TO_KB
from wiki.schema import validate_entry

RAW_REAL_DIR = BASE_DIR / "data" / "raw_real"
CHUNKS_PATH = BASE_DIR / "data" / "wiki_chunks.json"
ENTRIES_PATH = BASE_DIR / "data" / "wiki_entries.json"

# 提示词的核心约束：只依据原文、输出纯 JSON、必须带出处、不许编造
SYSTEM_PROMPT = """你是知识库编译助手。只依据用户给出的【原文块】抽取一条 Wiki 条目，严禁使用原文之外的任何知识。
必须输出合法 JSON，不要加解释、不要加 markdown 代码块，字段固定为：
{
  "title": "不超过 15 字的短标题",
  "summary": "一两句概述，只能复述原文信息",
  "facts": ["关键事实1", "关键事实2"],
  "chunk_ids": ["原文块编号"]
}
硬性要求：
1. facts 只放数字、型号、专有名词或短结论，不要塞整句话；
2. chunk_ids 必须原样填写提供的原文块编号，用于反查出处；
3. 原文块没有实质信息时，facts 填空数组 []，不要编造；
4. facts 里禁止写「文档来源」「chunk_id」这类出处元数据，出处由程序单独记录；
5. facts 只能写原文明确写出的内容，禁止写「未填写」「无」等推断性结论；
6. 禁止把原文没出现的具体名词补进 facts（如原文只写「燃气」，不得补成「燃气灶具」）。"""


def build_chunks():
    """读真实 txt，切块并给每块标上 kb_id，返回 chunk 列表。"""
    all_chunks = []
    for path in sorted(RAW_REAL_DIR.glob("*.txt")):
        text = chunker.clean_text(path.read_text(encoding="utf-8"))
        pieces = chunker.split_text(text)

        # 从 parse_docx 的映射表找 kb_id；没配过的文件默认归到 kb_other
        kb_id = FILE_TO_KB.get(path.stem + ".docx", "kb_other")

        for idx, piece in enumerate(pieces):
            all_chunks.append({
                "chunk_id": f"{path.name}#{idx}",  # 唯一编号，Wiki 条目的出处就指它
                "source": path.name,
                "index": idx,
                "kb_id": kb_id,
                "text": piece,
                "chars": len(piece),
            })
        print(f"{path.name}: {len(text)} 字 -> {len(pieces)} 块 | kb_id={kb_id}")

    CHUNKS_PATH.parent.mkdir(parents=True, exist_ok=True)
    CHUNKS_PATH.write_text(json.dumps(all_chunks, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"切分结果已存：{CHUNKS_PATH}")
    return all_chunks


def parse_json_from_llm(text):
    """从模型输出里抠出 JSON 对象，容忍 ```json 包裹或前后多余文字。"""
    # 去掉常见的 markdown 代码块围栏
    cleaned = re.sub(r"```(?:json)?", "", text, flags=re.IGNORECASE)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("模型没有返回 JSON 对象")
    return json.loads(cleaned[start:end + 1])


def compile_one(chunk, client):
    """把单个原文块编译成一条 Wiki 条目。"""
    # 把块编号和正文一起送进去，让模型能照抄 chunk_id 作为出处
    prompt = f"原文块编号：{chunk['chunk_id']}\n原文内容：\n{chunk['text']}"
    raw = client.ask("请依据上面的原文块抽取一条 Wiki 条目。",
                     context=prompt,
                     system_prompt=SYSTEM_PROMPT)
    data = parse_json_from_llm(raw)

    # 组装成统一 Schema，出处字段由代码强制写入，不信任模型自己乱填
    entry = {
        # wiki_id 直接用全局唯一的 chunk_id（含文件名），避免同一 kb_id 下多个文件撞号
        "wiki_id": chunk["chunk_id"],
        "title": data.get("title", ""),
        "kb_id": chunk["kb_id"],
        "summary": data.get("summary", ""),
        "facts": data.get("facts", []),
        "source": chunk["source"],
        "chunk_ids": [chunk["chunk_id"]],   # 代码强制写真实块号，杜绝幻觉出处
        "updated_at": str(date.today()),
        "status": "active",
    }
    return entry


def main():
    parser = argparse.ArgumentParser(description="编译 LLM Wiki 条目")
    parser.add_argument("--limit", type=int, default=3, help="本次最多编译几块（本地模型慢，默认 3）")
    parser.add_argument("--dry-run", action="store_true", help="只切块，不调用大模型")
    args = parser.parse_args()

    chunks = build_chunks()
    if args.dry_run:
        print("--dry-run 模式：跳过大模型编译")
        return

    valid_ids = {c["chunk_id"] for c in chunks}
    client = llm_client.LLMClient()
    entries = []

    for i, chunk in enumerate(chunks[:args.limit], 1):
        print(f"\n[{i}/{min(args.limit, len(chunks))}] 编译 {chunk['chunk_id']} ...")
        try:
            entry = compile_one(chunk, client)
            problems = validate_entry(entry, valid_ids)
            if problems:
                print("  校验未通过：", problems)
                entry["status"] = "needs_review"
            entries.append(entry)
            print("  标题：", entry["title"])
            print("  facts：", entry["facts"])
        except Exception as e:
            print("  编译失败：", type(e).__name__, e)

    ENTRIES_PATH.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已生成 {len(entries)} 条 Wiki 条目 -> {ENTRIES_PATH}")


if __name__ == "__main__":
    main()
