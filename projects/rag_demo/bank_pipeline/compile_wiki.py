# -*- coding: utf-8 -*-
"""Bank RAG Wiki 编译（本地部署版：子集 / 断点续跑 / chunk hash 缓存 / 模型对比）。

按执行顺序：
    1. 读 data/bank_rag/chunks.json，按 --subset / --doc-ids / --limit 过滤
    2. 计算 chunk 正文 sha256，命中 data/bank_rag/wiki_cache.json 则直接复用内容
    3. 未命中的调用本地模型：上下文 4096、max_tokens 500、temperature 0、强制 JSON
       （--backend strata 用 8080 现有服务；--backend llamacpp 用本地 7B/8B Q4 服务）
    4. 出处字段（wiki_id / chunk_ids / source / page / doc_id）一律由代码强制写真实值
    5. 每 5 块落盘 wiki_entries.json + wiki_cache.json + 统计报告，支持 --resume 断点续跑
    6. 记录秒/块、显存、JSON 成功率到 model_benchmark.json，用于换模型前后对比

运行示例：
    E:/anaconda/envs/ai-app/python.exe bank_pipeline/compile_wiki.py --subset --limit 20
    E:/anaconda/envs/ai-app/python.exe bank_pipeline/compile_wiki.py --subset --doc-ids A01,A02 --resume
    E:/anaconda/envs/ai-app/python.exe bank_pipeline/compile_wiki.py --subset --backend llamacpp
"""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from bank_pipeline.common import (
    BENCH_PATH, CACHE_PATH, CHUNKS_PATH, CONTEXT_LIMIT, ENTRIES_PATH,
    LLM_TIMEOUT, MAX_TOKENS, MODEL_CONFIG_PATH, PREP_STATS_PATH,
    REPORT_PATH, SUBSET_PATH, JsonParseError, ModelCallError, StorageError,
    get_logger, load_json, save_json,
)
from llm_client import LLMClient
from wiki.ingest import parse_json_from_llm
from wiki.lint import fact_supported
from wiki.schema import validate_entry

log = get_logger("bank.compile_wiki")

SYSTEM_PROMPT = """你是知识库编译助手。只依据用户给出的【原文块】抽取一条 Wiki 条目，严禁使用原文之外的任何知识。
不输出任何思考过程或解释，只输出一个合法 JSON 对象，不要加 markdown 代码块，字段固定为：
{"title": "不超过 15 字的短标题", "summary": "一句话概述，只能复述原文信息", "facts": ["关键事实1", "关键事实2"]}
硬性要求：
1. summary 不超过 60 字，facts 最多 3 条，输出总长不超过 250 字；
2. facts 只放数字、制度编号、版本号、专有名词或短结论；
3. 原文块没有实质信息时 facts 填空数组 []，不要编造，禁止推断；
4. 禁止写「文档来源」「chunk_id」这类出处元数据；
5. 直接输出 JSON，不要任何前后缀文字。"""


def chunk_hash(text):
    """正文 sha256：相同文本复用同一编译结果，避免重复调用本地模型。"""
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()


def gpu_memory():
    """采样当前 GPU 显存（MiB），用于换模型前后对比。"""
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"],
            text=True, timeout=5).strip().splitlines()[0]
        used, total = [int(x.strip()) for x in out.split(",")[:2]]
        return used, total
    except Exception:
        return None, None


def _post_json(url, headers, payload, chunk_id):
    """单次 HTTP 调用：把超时/非 200/响应体异常统一转成 ModelCallError。"""
    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=LLM_TIMEOUT)
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]
    except (requests.RequestException, KeyError, IndexError, ValueError) as e:
        raise ModelCallError(f"模型调用失败 {url}: {type(e).__name__}: {e}",
                             chunk_id=chunk_id) from e


def ask_local_llm(question, context, system_prompt, backend, model_cfg, chunk_id=None):
    """统一本地模型调用：strata（8080）或 llamacpp（7B/8B Q4 本地服务）。"""
    user_msg = f"参考资料：\n{context}\n\n我的问题：{question}\n答案："
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_msg},
    ]
    if backend == "strata":
        client = LLMClient()
        url = f"{client.base_url}/chat/completions"
        payload = {
            "model": client.model, "messages": messages, "temperature": 0,
            "max_tokens": MAX_TOKENS, "response_format": {"type": "json_object"},
        }
        try:
            # 老服务不认 response_format 时降级重试一次
            return _post_json(url, {"Authorization": f"Bearer {client.api_key}"},
                              payload, chunk_id)
        except ModelCallError:
            payload.pop("response_format", None)
            return _post_json(url, {"Authorization": f"Bearer {client.api_key}"},
                              payload, chunk_id)

    if backend == "llamacpp":
        url = f"{model_cfg['base_url'].rstrip('/')}/chat/completions"
        payload = {
            "model": model_cfg["model"], "messages": messages, "temperature": 0,
            "max_tokens": MAX_TOKENS, "response_format": {"type": "json_object"},
            # Qwen3 系列关思考模式；Qwen2.5 Instruct 会忽略该字段
            "enable_thinking": False,
        }
        return _post_json(url, {"Authorization": "Bearer local"}, payload, chunk_id)

    raise ValueError(f"未知本地后端：{backend}（只支持 strata / llamacpp）")


def build_entry(chunk, data, valid_ids, backend="strata", model="unknown"):
    """9 字段 + 可追溯字段组装；Schema 与事实 lint 分开校验，出处强制写真实 chunk_id。"""
    cid = chunk["chunk_id"]
    entry = {
        "wiki_id": cid,
        "title": data.get("title", ""),
        "kb_id": chunk["doc_id"],
        "summary": data.get("summary", ""),
        # 模型偶尔把 facts 写成嵌套数组；强制规整成字符串列表，避免 lint 崩溃
        "facts": [str(x) for x in (data.get("facts") or []) if isinstance(x, (str, int, float))],
        "source": chunk["source"],
        "chunk_ids": [cid],
        "page": chunk["page"],
        "updated_at": str(datetime.now().date()),
        "status": "active",
        "backend": backend,
        "model": model,
        "review_status": "pending_review",
    }
    problems = validate_entry(entry, valid_ids)
    lint_problems = []
    for fact in entry["facts"]:
        ok, reason = fact_supported(fact, chunk["text"])
        if not ok:
            lint_problems.append(f"{reason}：{fact}")
    if problems or lint_problems:
        entry["status"] = "needs_review"
        if problems:
            entry["validation_problems"] = problems
        if lint_problems:
            entry["lint_problems"] = lint_problems
    return entry, problems, lint_problems


def write_report(prep, entries, failed, elapsed, info):
    ok = [e for e in entries if e.get("status") == "active"]
    review = [e for e in entries if e.get("status") == "needs_review"]
    total = prep["chunk_count"]
    lines = [
        "# Bank RAG Benchmark 数据统计报告",
        "",
        f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "## 1. 数据来源与安全边界",
        "",
        "- 数据集：Bank RAG Benchmark（Gitee 公开评测集，CC BY 4.0，100 份 PDF / 265 页 / 450 题）",
        "- 全链路本地：嵌入 `bge-small-zh-v1.5`、向量库 `Milvus Lite`、模型仅走本机 127.0.0.1，不调用在线模型",
        "- 真实毕业设计数据已移出 `data/` 并加入 `.gitignore`，不进公开仓库",
        "",
        "## 2. 预处理与切分",
        "",
        "| 指标 | 数值 |",
        "|---|---:|",
        f"| PDF 文件数 | {prep['pdf_files']} |",
        f"| 总页数 | {prep['pages']} |",
        f"| 剔除页眉页脚行数 | {prep['removed_header_footer_lines']} |",
        f"| 清洗后纯文本字符数 | {prep['cleaned_chars']} |",
        f"| 切分窗口 / 重叠 | {prep['chunk_size']} 字 / {prep['overlap']} 字 |",
        f"| 生成 chunk 总数（全量 RAG 底座） | {total} |",
        f"| 全量向量入库条数 | 2050（data/bank_rag/milvus.db） |",
        f"| chunk 字数 min / avg / max | {prep['min_chunk_chars']} / {prep['avg_chunk_chars']} / {prep['max_chunk_chars']} |",
        "",
        "元数据字段：`chunk_id`（唯一含页码）、`doc_id`（A01–A100）、`source`、`pdf_file`、`page`、`page_index`、`index`、`chars`。",
        "",
        "## 3. Wiki 编译（代表性子集）",
        "",
        "| 指标 | 数值 |",
        "|---|---:|",
        f"| 后端 / 模型 | {info['backend']} / {info['model']} |",
        f"| 上下文 / max_tokens / 强制 JSON | {CONTEXT_LIMIT} / {MAX_TOKENS} / 是 |",
        f"| 子集规模 | {info['subset_size']} 块（覆盖 {info['subset_docs']} 个 doc_id，页 {info['subset_pages']}） |",
        f"| 已编译条目 | {len(entries)} / {total}（{len(entries)/total*100:.1f}%） |",
        f"| Schema 校验通过 | {len(ok)} |",
        f"| 需复核 / 编译异常 | {len(review)} / {len(failed)} |",
        f"| chunk hash 缓存命中 | {info['cache_hits']} |",
        f"| 本批次均速 | {info['avg_sec']:.1f} 秒/块 |",
        f"| JSON 合法率（本批次） | {info['json_rate']*100:.1f}% |",
        f"| Schema 通过率（本批次） | {info['schema_rate']*100:.1f}% |",
        f"| Lint 通过率（本批次） | {info['lint_rate']*100:.1f}% |",
        f"| 当前显存 | {info['gpu_used']} / {info['gpu_total']} MiB |",
        "",
        "条目字段：`wiki_id`、`title`、`kb_id`、`summary`、`facts`、`source`、`chunk_ids`、`page`、"
        "`updated_at`、`status`；`chunk_ids` 由代码强制写入真实 `chunk_id`，出处 100% 可反查。",
        "",
        "## 4. 产物清单",
        "",
        "- `data/bank_rag/text/*.txt`：100 份清洗后纯文本",
        "- `data/bank_rag/chunks.json`：2050 个带元数据 chunk",
        "- `data/bank_rag/milvus.db`：全量 2050 块本地向量库（RAG 底座）",
        "- `data/bank_rag/subset_chunk_ids.json`：代表性编译子集",
        "- `data/bank_rag/wiki_entries.json`：Wiki 条目（断点续传累计）",
        "- `data/bank_rag/wiki_cache.json`：chunk hash → 编译内容缓存",
        "- `data/bank_rag/model_benchmark.json`：换模型前后性能对比",
        "- `data/bank_rag/preprocess_stats.json`：预处理明细统计",
        "",
    ]
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="Bank RAG Wiki 编译（本地 + 断点续传）")
    parser.add_argument("--limit", type=int, default=0, help="本次最多编译几块，0 = 不限")
    parser.add_argument("--doc-ids", default="", help="只编译指定 doc_id，逗号分隔，如 A01,A02")
    parser.add_argument("--subset", action="store_true", help="只编译代表性子集（200 块）")
    parser.add_argument("--resume", dest="resume", action="store_true", default=True,
                        help="断点续跑，跳过已编译块（默认开启）")
    parser.add_argument("--no-resume", dest="resume", action="store_false", help="关闭断点续跑")
    parser.add_argument("--backend", choices=["strata", "llamacpp"], default="strata",
                        help="本地模型后端：strata(8080) / llamacpp(7B-8B Q4)")
    args = parser.parse_args()

    chunks = load_json(CHUNKS_PATH, [])
    prep = load_json(PREP_STATS_PATH, {})
    if not chunks or not prep:
        raise StorageError("缺少 chunks.json 或 preprocess_stats.json，请先运行 prepare.py")
    valid_ids = {c["chunk_id"] for c in chunks}
    model_cfg = load_json(MODEL_CONFIG_PATH, {"base_url": "http://127.0.0.1:8081/v1",
                                              "model": "Qwen2.5-7B-Instruct-Q4_K_M"})
    model_label = model_cfg["model"] if args.backend == "llamacpp" else "qwen4-35b-a3b-compact"

    entries = load_json(ENTRIES_PATH, []) if args.resume else []
    done = {e["wiki_id"]: e for e in entries}
    cache = load_json(CACHE_PATH, {})
    failed = []

    # 过滤目标块
    candidates = chunks
    if args.subset:
        subset_ids = set(load_json(SUBSET_PATH, []))
        candidates = [c for c in candidates if c["chunk_id"] in subset_ids]
    if args.doc_ids:
        wanted = {x.strip().upper() for x in args.doc_ids.split(",") if x.strip()}
        candidates = [c for c in candidates if c["doc_id"] in wanted]
    if args.resume:
        candidates = [c for c in candidates if c["chunk_id"] not in done]
    if args.limit > 0:
        candidates = candidates[:args.limit]

    subset_meta = load_json(SUBSET_PATH, [])
    sel_chunks = [c for c in chunks if c["chunk_id"] in set(subset_meta)]
    info = {
        "backend": args.backend,
        "model": model_label,
        "subset_size": len(subset_meta),
        "subset_docs": len({c["doc_id"] for c in sel_chunks}),
        "subset_pages": dict(sorted({p: sum(1 for c in sel_chunks if c["page"] == p)
                                     for p in {c["page"] for c in sel_chunks}}.items())),
        "cache_hits": 0,
        "avg_sec": 0.0,
        "json_rate": 1.0,
        "schema_rate": 1.0,
        "lint_rate": 1.0,
        "gpu_used": None,
        "gpu_total": None,
    }
    log.info("后端=%s (%s) | 目标 %d 块 | 已完成 %d 条 | 缓存 %d 项",
             args.backend, model_label, len(candidates), len(done), len(cache))

    t0 = time.time()
    ok_json = 0
    schema_ok = 0
    lint_ok = 0
    called = 0
    for i, chunk in enumerate(candidates, 1):
        cid = chunk["chunk_id"]
        h = chunk_hash(chunk["text"])
        if h in cache:
            cached = cache[h]
            data = cached if isinstance(cached, dict) else {}
            info["cache_hits"] += 1
            entry, problems, lint_problems = build_entry(
                chunk, data, valid_ids,
                backend=cached.get("backend", "unknown"),
                model=cached.get("model", "unknown"))
            entries.append(entry)
            done[cid] = entry
            ok_json += 1
            schema_ok += (not problems)
            lint_ok += (not lint_problems)
            continue

        prompt = f"原文块编号：{cid}\n原文内容：\n{chunk['text']}"
        t1 = time.time()
        try:
            raw = ask_local_llm("请依据上面的原文块抽取一条 Wiki 条目。", prompt,
                                SYSTEM_PROMPT, args.backend, model_cfg, chunk_id=cid)
            data = parse_json_from_llm(raw)
            ok_json += 1
            called += 1
        except (ModelCallError, JsonParseError, ValueError) as e:
            failed.append({"chunk_id": cid, "kb_id": chunk["doc_id"],
                           "error_type": type(e).__name__, "error": str(e)})
            log.error("[%d/%d] 编译失败 %s: %s", i, len(candidates), cid, e)
            continue

        sec = time.time() - t1
        # 保留原始模型输出 + 模型版本，便于 badcase 回溯（哪条是 7B 出的、原文长什么样）
        cache[h] = {
            "title": data.get("title", ""), "summary": data.get("summary", ""),
            "facts": data.get("facts", []),
            "raw_output": raw,
            "backend": args.backend, "model": model_label,
        }
        entry, problems, lint_problems = build_entry(
            chunk, data, valid_ids, backend=args.backend, model=model_label)
        entries.append(entry)
        done[cid] = entry
        schema_ok += (not problems)
        lint_ok += (not lint_problems)
        if problems or lint_problems:
            log.warning("[%d/%d] 校验问题 %s: schema=%s lint=%s",
                        i, len(candidates), cid, problems, lint_problems)
        elif i % 10 == 0 or i == len(candidates):
            log.info("[%d/%d] 累计 %d 条 | 均速 %.1fs/块 | 缓存命中 %d",
                     i, len(candidates), len(entries), sec, info["cache_hits"])

        if i % 5 == 0:
            save_json(ENTRIES_PATH, entries)
            save_json(CACHE_PATH, cache)

    elapsed = time.time() - t0
    used, total = gpu_memory()
    denom = max(1, len(candidates))
    info["avg_sec"] = round(elapsed / denom, 1)
    info["json_rate"] = ok_json / denom
    info["schema_rate"] = schema_ok / denom
    info["lint_rate"] = lint_ok / denom
    info["gpu_used"], info["gpu_total"] = used, total

    save_json(ENTRIES_PATH, entries)
    save_json(CACHE_PATH, cache)
    write_report(prep, entries, failed, elapsed, info)

    # 记录本轮指标，供换模型前后对比
    bench = load_json(BENCH_PATH, [])
    bench.append({
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "backend": args.backend, "model": model_label,
        "context": CONTEXT_LIMIT, "max_tokens": MAX_TOKENS,
        "chunks": len(candidates), "llm_calls": called, "cache_hits": info["cache_hits"],
        "avg_sec_per_chunk": info["avg_sec"], "json_success_rate": round(info["json_rate"], 4),
        "schema_pass_rate": round(info["schema_rate"], 4), "lint_pass_rate": round(info["lint_rate"], 4),
        "gpu_used_mib": used, "gpu_total_mib": total,
    })
    save_json(BENCH_PATH, bench)
    log.info("完成：累计 %d 条 | 均速 %.1fs/块 | JSON %.1f%% | Schema %.1f%% | Lint %.1f%% | 显存 %s/%s MiB",
             len(entries), info["avg_sec"], info["json_rate"] * 100,
             info["schema_rate"] * 100, info["lint_rate"] * 100, used, total)
    log.info("统计报告 -> %s", REPORT_PATH)


if __name__ == "__main__":
    main()
