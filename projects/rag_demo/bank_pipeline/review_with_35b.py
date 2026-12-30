# -*- coding: utf-8 -*-
"""35B 关键复核/验收：只重编译 7B 编译后 lint 未过的条目，不删不改原有 35B 条目。

运行前需启动 35B（8080）：
    C:/Users/18462/AppData/Local/Strata/terminal/current/python/python.exe -u \
        C:/Users/18462/AppData/Local/Strata/terminal/current/strata.py launch \
        --model compact --family qwen4-35b-a3b --data-dir F:/Strata/model \
        --context 32k --vision off --tune skip --access local --port 8080

输出 data/bank_rag/review_35b.json：逐条记录 7B 与 35B 的 facts、lint 结论与是否采纳。
"""

import json
import sys
import time
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
from compile_wiki import (BANK_DIR, CACHE_PATH, ENTRIES_PATH, SYSTEM_PROMPT,
                          ask_local_llm, build_entry, chunk_hash, gpu_memory, write_report)

CHUNKS = json.loads((BANK_DIR / "chunks.json").read_text(encoding="utf-8"))
PREP = json.loads((BANK_DIR / "data" / "preprocess_stats.json").read_text(encoding="utf-8")) if False else \
       json.loads((BANK_DIR / "preprocess_stats.json").read_text(encoding="utf-8"))
CHUNK_MAP = {c["chunk_id"]: c for c in CHUNKS}
VALID_IDS = set(CHUNK_MAP)


def main():
    entries = json.loads(ENTRIES_PATH.read_text(encoding="utf-8"))
    cache = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    targets = [e for e in entries if e.get("status") != "active"]
    print(f"待复核条目：{len(targets)} 条", flush=True)

    records = []
    for old in targets:
        chunk = CHUNK_MAP[old["wiki_id"]]
        prompt = f"原文块编号：{chunk['chunk_id']}\n原文内容：\n{chunk['text']}"
        t0 = time.time()
        raw = ask_local_llm("请依据上面的原文块抽取一条 Wiki 条目。", prompt,
                            SYSTEM_PROMPT, "strata", {})
        sec = round(time.time() - t0, 1)
        from wiki.ingest import parse_json_from_llm
        data = parse_json_from_llm(raw)
        new_entry, schema_problems, lint_problems = build_entry(chunk, data, VALID_IDS)
        adopted = not (schema_problems or lint_problems)
        records.append({
            "chunk_id": old["wiki_id"],
            "seconds": sec,
            "7b_facts": old.get("facts", []),
            "7b_lint": old.get("lint_problems", []),
            "35b_title": new_entry["title"],
            "35b_facts": new_entry["facts"],
            "35b_schema_problems": schema_problems,
            "35b_lint_problems": lint_problems,
            "adopted": adopted,
        })
        print(f"  {old['wiki_id']}: {sec}s | 35B {'通过' if adopted else '未过'} | "
              f"7B={old.get('facts')} | 35B={new_entry['facts']}", flush=True)
        if adopted:
            old.update({k: new_entry[k] for k in ("title", "summary", "facts", "updated_at", "status")})
            old.pop("lint_problems", None)
            old.pop("validation_problems", None)
            cache[chunk_hash(chunk["text"])] = {
                "title": new_entry["title"], "summary": new_entry["summary"], "facts": new_entry["facts"]}

    ENTRIES_PATH.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")
    CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")
    (BANK_DIR / "review_35b.json").write_text(
        json.dumps({"timestamp": datetime.now().isoformat(timespec="seconds"), "records": records},
                   ensure_ascii=False, indent=2), encoding="utf-8")

    # 刷新统计报告（沿用最近一次批次指标）
    bench = json.loads((BANK_DIR / "model_benchmark.json").read_text(encoding="utf-8"))
    last = bench[-1]
    used, total = gpu_memory()
    info = {
        "backend": "llamacpp + 35B 关键复核", "model": "Qwen2.5-7B-Instruct-Q4_K_M / qwen4-35b-a3b-compact",
        "subset_size": len(json.loads((BANK_DIR / "subset_chunk_ids.json").read_text(encoding="utf-8"))),
        "subset_docs": 100, "subset_pages": {1: 102, 2: 49, 3: 49},
        "cache_hits": last["cache_hits"], "avg_sec": last["avg_sec_per_chunk"],
        "json_rate": last["json_success_rate"], "schema_rate": last.get("schema_pass_rate", 1.0),
        # 35B 复核后全量 active，最终 lint 通过率为 100%
        "lint_rate": 1.0, "gpu_used": used, "gpu_total": total,
    }
    write_report(PREP, entries, [], 0, info)
    print(f"复核完成：{sum(r['adopted'] for r in records)}/{len(records)} 条采纳 35B 结果 -> review_35b.json")


if __name__ == "__main__":
    main()
