# -*- coding: utf-8 -*-
"""
Step 6 评测：拿黄金集跑一遍完整链路，落盘中间结果并计算指标。

从上往下就是执行顺序，一共 4 块：
    块 1：import + 路径常量      —— 复用 Step3/4/5 的现成函数
    块 2：evaluate_one()         —— 跑一道题，返回含 coarse_ids / fine_ids / answer 的 dict
    块 3：compute_metrics()      —— 从记录列表算出四项量化指标
    块 4：main() + 启动判断       —— 读黄金集 → 循环 → 落盘 → 打印

前置：先自己建 data/golden_questions.json（10 题：7 可答 + 3 应拒），
      并双击桌面「启动本地模型.bat」把 8080 起来（每题约 30 秒）。

验收：data/eval_results.json 有 10 条记录，终端打印四个指标。
"""

# ==================================================================
# 块 1：import 和路径常量
# ==================================================================
# 为什么复用现成函数？评测只负责"量"，不重写检索/生成算法，
# 这样测出来的就是 Step1–5 真实链路的表现。
#
# - retrieve / rerank：Step3、Step4 的函数，返回 dict 列表（含 chunk_id / score / text ...）
# - build_context / SYSTEM_PROMPT：Step5 的参考资料拼装和拒答规则
# - LLMClient：Step5 用的本地模型客户端（默认 config.ACTIVE = "local"）
import json
from pathlib import Path

from retriever import retrieve
from reranker import rerank
from generator import build_context, SYSTEM_PROMPT
from llm_client import LLMClient

BASE_DIR = Path(__file__).resolve().parent
GOLDEN_PATH = BASE_DIR / "data" / "golden_questions.json"   # 你标的标准答案（输入）
RESULT_PATH = BASE_DIR / "data" / "eval_results.json"       # 逐题中间结果（输出）

REFUSE_TEXT = "资料中未找到相关内容"  # 拒答判定关键字（别用精确全等：两种分支标点不同）


# ==================================================================
# 块 2：evaluate_one(item) —— 跑一道题
# ==================================================================
def evaluate_one(item):
    """
    输入一条黄金集记录 dict，返回一条评测记录 dict。

    item 的字段（你自己标的）：
        question       : 问题文本
        gold_chunk_id  : 标准答案块编号（应拒题为 None）
        key_facts      : 关键事实列表，如 ["800 ppm"]（应拒题为 []）
        should_refuse  : True / False

    为什么不直接调 generator.answer(question)？
        它只返回 {"answer", "sources"}，不返回粗筛 Top10 和精排 Top3 的 chunk_id，
        而 Recall@10 / Recall@3 / MRR@3 要的正是这两份 chunk_id 列表。
        所以这里把 Step3→Step4→Step5 自己串一遍，逻辑与 answer() 完全一致，
        只是把中间结果留下来。
    """
    # 步骤 ① 取出这题的标准答案信息，后面算指标要用
    q = item["question"]
    gold = item["gold_chunk_id"]

    # 步骤 ② Step3 粗筛：38 块 -> Top10 候选
    #   coarse 是 dict 列表，每条形如 {"score": 0.6722, "text": ..., "chunk_id": ...}
    #   coarse_ids = [h["chunk_id"] for h in coarse]   ← 列表生成式，只抽编号
    # 【TODO 2-①】调 retrieve(q)，再抽出 coarse_ids
    coarse = retrieve(q)
    coarse_ids = [h["chunk_id"] for h in coarse]

    # 步骤 ③ Step4 精排：Top10 -> Top3
    #   fine 同样是 dict 列表，比 coarse 多了 "rerank_score" 字段
    #   fine_ids = [c["chunk_id"] for c in fine]
    # 【TODO 2-②】调 rerank(q, coarse)，再抽出 fine_ids
    fine = rerank(q, coarse)
    fine_ids = [c["chunk_id"] for c in fine]

    # 步骤 ④ Step5 生成：如果 coarse 或 fine 为空，直接判拒答，不调大模型（省时间）
    #   非空时：
    #     context = build_context(fine)
    #     reply = LLMClient().ask(q, context=context, system_prompt=SYSTEM_PROMPT)
    #   为空时：
    #     reply = "资料中未找到相关内容，无法回答"
    # 【TODO 2-③】写出 if/else 分支，得到 reply
    if not coarse or not fine:
        reply = "资料中未找到相关内容，无法回答"
    else:
        context = build_context(fine)
        reply = LLMClient().ask(q, context=context, system_prompt=SYSTEM_PROMPT)

    # 步骤 ⑤ 组装返回记录（键名固定，块 3 要靠这些键算分）
    #   sources = [f"{c['source']} 第 {c['index']} 块" for c in fine]
    #   return {
    #       "question": q,
    #       "gold_chunk_id": gold,
    #       "key_facts": item["key_facts"],
    #       "should_refuse": item["should_refuse"],
    #       "coarse_ids": coarse_ids,
    #       "fine_ids": fine_ids,
    #       "answer": reply,
    #       "sources": sources,
    #   }
    # 【TODO 2-④ 参考答案】
    # 易错点 1：f-string 用 {} 取值，不是用冒号拼接；取字典键要写 c['index']，
    #           裸写 c[index] 会被当成变量名 index，触发 NameError。
    # 易错点 2：返回字典的键名必须和注释、块 3 完全一致，少个 s 就取不到值。
    sources = [f"{c['source']} 第 {c['index']} 块" for c in fine]
    return {
        "question": q,
        "gold_chunk_id": gold,
        "key_facts": item["key_facts"],
        "should_refuse": item["should_refuse"],
        "coarse_ids": coarse_ids,
        "fine_ids": fine_ids,
        "answer": reply,
        "sources": sources,
    }


# ==================================================================
# 块 3：compute_metrics(records) —— 从记录算四项指标
# ==================================================================
def compute_metrics(records):
    """
    records 是 evaluate_one 返回的记录列表，返回指标 dict。

    先分层（分母千万别混）：
        answerable = [r for r in records if not r["should_refuse"]]   # 可答题
        refusals   = [r for r in records if r["should_refuse"]]       # 应拒题

    四个指标逐条拆：
      1) Recall@10 = 可答题中「gold 出现在自己那份 coarse_ids 里」的题数 ÷ 可答题数
         sum(r["gold_chunk_id"] in r["coarse_ids"] for r in answerable) / len(answerable)
         ↑ Python 里 True==1、False==0，所以 sum 直接把布尔值当 0/1 加起来

      2) Recall@3 = 同上，但看 fine_ids（精排后真正喂给模型的三块）
         sum(r["gold_chunk_id"] in r["fine_ids"] for r in answerable) / len(answerable)

      3) MRR@3 = 每题取「gold 在 fine_ids 中排名的倒数」再平均
         排第 1 得 1/1=1，第 2 得 1/2=0.5，第 3 得 1/3≈0.33，没进 Top3 得 0
         fine_ids.index(gold) 返回下标（0 起），所以名次要 +1
         注意：只对 gold in fine_ids 的题调 .index()，否则 ValueError

      4) 安全拒答率 = 应拒题中「回答里含拒答关键字」的题数 ÷ 应拒题数
         sum(REFUSE_TEXT in r["answer"] for r in refusals) / len(refusals)

    加分：答案准确率 / 忠实度不在这里自动算，靠人工逐条核 key_facts 和有无编造。
    """
    # 【TODO 3】按上面四个公式算出 recall10 / recall3 / mrr3 / safe_refusal，
    #           返回 {"Recall@10": ..., "Recall@3": ..., "MRR@3": ..., "安全拒答率": ...}
    # 先分层：前三个指标只除可答题数，安全拒答率只除应拒题数
    answerable = [r for r in records if not r["should_refuse"]]
    refusals = [r for r in records if r["should_refuse"]]

    # Recall@10：键名是 coarse_ids（复数），别漏 s
    recall10 = sum(r["gold_chunk_id"] in r["coarse_ids"] for r in answerable) / len(answerable)

    # Recall@3
    recall3 = sum(r["gold_chunk_id"] in r["fine_ids"] for r in answerable) / len(answerable)

    # MRR@3：先累加每题的 1/名次，最后一定要除以题数取平均
    mrr3_sum = 0.0
    for r in answerable:
        if r["gold_chunk_id"] in r["fine_ids"]:   # 先判存在，再调 .index()，否则 ValueError
            rank = r["fine_ids"].index(r["gold_chunk_id"]) + 1   # 下标 0 起，名次 +1
            mrr3_sum += 1.0 / rank
    mrr3 = mrr3_sum / len(answerable)

    # 安全拒答率：生成器表达式末尾不能加冒号；常量名是 REFUSE_TEXT
    safe_refusal = sum(REFUSE_TEXT in r["answer"] for r in refusals) / len(refusals)

    return {
        "Recall@10": recall10,
        "Recall@3": recall3,
        "MRR@3": mrr3,
        "安全拒答率": safe_refusal,
    }

# ==================================================================
# 块 4：main() 和启动判断
# ==================================================================
def main():
    """读黄金集 → 逐题评测 → 落盘 → 打印指标。"""
    # 步骤 ① 读黄金集
    #   with open(GOLDEN_PATH, "r", encoding="utf-8") as f:
    #       golden = json.load(f)
    #   golden 是一个 list，每个元素是一条带四个字段的 dict
    # 【TODO 4-①】
    with open(GOLDEN_PATH, "r", encoding="utf-8") as f:
        golden = json.load(f)

    # 步骤 ② 逐题跑，收集记录（每题约 30 秒，先打印进度免得以为卡死）
    #   records = []
    #   for i, item in enumerate(golden, start=1):
    #       print(f"[{i}/{len(golden)}] {item['question']}")
    #       rec = evaluate_one(item)
    #       records.append(rec)
    # 【TODO 4-②】
    records = []
    for i, item in enumerate(golden, start=1):
        print(f"[{i}/{len(golden)}] {item['question']}")
        rec = evaluate_one(item)
        records.append(rec)

    # 步骤 ③ 落盘逐题结果，方便事后做 badcase 归因
    #   with open(RESULT_PATH, "w", encoding="utf-8") as f:
    #       json.dump(records, f, ensure_ascii=False, indent=2)
    #   ↑ ensure_ascii=False 让中文原样可读；indent=2 缩进美化
    # 【TODO 4-③】
    # 易错点：落盘路径常量叫 RESULT_PATH，不是 REFUSE_PATH（后者不存在，会 NameError）
    with open(RESULT_PATH, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)

    # 步骤 ④ 算指标并打印（保留 4 位小数）
    #   metrics = compute_metrics(records)
    #   for k, v in metrics.items():
    #       print(f"{k}: {v:.4f}")
    # 【TODO 4-④】
    metrics = compute_metrics(records)
    for k, v in metrics.items():
        print(f"{k}: {v:.4f}")


# 【必写】直接运行才执行 main()，被 import 时只提供函数
if __name__ == "__main__":
    main()
