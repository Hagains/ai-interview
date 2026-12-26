# -*- coding: utf-8 -*-
"""
Step 5：生成答案（RAG 最后一步）
作用：把 Step4 精排出的 Top3 原文拼进参考资料，连同 system 规则一起交给大模型，
      让模型「只依据资料作答，资料里没有就拒答」，并带上出处。

完整链路：
  问题 -> Step1 切分好的库 -> Step2 向量 -> Step3 粗筛 Top10 -> Step4 精排 Top3
       -> Step5 拼参考资料 + system 约束 -> 本地大模型生成答案

为什么必须有 system 约束：
  粗筛和精排都只回答「哪块文字跟问题最像」，不回答「有没有答案」。
  像「主控板级维修流程是什么？」会命中写着「本手册不提供该流程」的块，
  没有硬约束时模型很容易顺着这些字自己编一套流程（幻觉）。

【怎么读这个文件】从上往下就是执行顺序：
  1. SYSTEM_PROMPT  回答规则
  2. build_context() 把 Top3 候选拼成带出处的参考资料文本
  3. answer()        主函数：粗筛 -> 精排 -> 拼资料 -> 调模型
  4. main()          演示三种情况
"""

import json
from pathlib import Path

from retriever import retrieve
from reranker import rerank
from llm_client import LLMClient

OUT_PATH = Path(__file__).resolve().parent / "data" / "answers.json"  # 生成结果落盘，供 Step6 评测核对

# system 角色消息：规定模型的行为边界，优先级高于 user 消息里的问题
SYSTEM_PROMPT = (
    "你是室内环境监测仪的资料问答助手。必须严格依据【参考资料】回答问题，"
    "不得使用资料以外的知识，不得推测或编造。"
    "如果参考资料中没有明确答案，或者资料明确说明不提供该内容，"
    "就只回答「资料中未找到相关内容，无法回答」，不要展开解释。"
    "如果回答了，请在末尾用「依据：《文件名》第 N 块」标出出处。"
)


def build_context(candidates):
    """把精排后的候选块拼成带编号和出处的参考资料文本。"""
    parts = []
    for i, c in enumerate(candidates, start=1):
        parts.append(
            f"[{i}] 来源：{c['source']} 第 {c['index']} 块\n{c['text']}"
        )
    return "\n\n".join(parts)


def answer(query):
    """
    主函数：输入一个问题，返回 {"answer": ..., "sources": [...]}。
    粗筛或精排为空时直接拒答，不调用大模型（省时间、也避免模型凭空编）。
    """
    coarse = retrieve(query)          # Step3：38 块 -> Top10 候选
    if not coarse:
        return {"answer": "资料中未找到相关内容，无法回答。", "sources": []}

    fine = rerank(query, coarse)      # Step4：Top10 -> Top3
    if not fine:
        return {"answer": "资料中未找到相关内容，无法回答。", "sources": []}

    context = build_context(fine)     # 拼出带出处的参考资料
    llm = LLMClient()                 # 默认 config.ACTIVE = "local"，走本地 Strata
    reply = llm.ask(query, context=context, system_prompt=SYSTEM_PROMPT)

    sources = [f"{c['source']} 第 {c['index']} 块" for c in fine]
    return {"answer": reply, "sources": sources}


def main():
    """演示：能答 / 资料明确不提供 / 完全无关 三种情况，并把结果写进 data/answers.json。"""
    questions = [
        "默认气体报警阈值是多少？",
        "主控板级维修流程是什么？",
        "2027年考研国家线是多少？",
    ]
    records = []
    for q in questions:
        print(f"\n问题：{q}")
        res = answer(q)
        print("  回答：", res["answer"])
        if res["sources"]:
            print("  参考资料：", " | ".join(res["sources"]))
        records.append({
            "question": q,
            "answer": res["answer"],
            "sources": res["sources"],
        })

    # 落在 data/answers.json：ensure_ascii=False 让中文原样可读，indent=2 缩进美化
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)
    print(f"\n已保存 {len(records)} 条结果到 {OUT_PATH}")


if __name__ == "__main__":
    main()
