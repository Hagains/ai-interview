"""跨库评测（D17–D19 填）。

在单库 evaluate.py 四项指标基础上补充：
- 路由准确率：target_kb 中选对的库占比
- 串库率：不该查的库被查了的比例
- 跨库召回：答案分布在多个库时是否都捞到

【TODO】
1. 给 data/golden_questions.json 扩到 30 题并加 target_kb 字段
2. 每题记录 chosen_kb_ids / coarse_ids / fine_ids / answer
3. 输出 data/eval_results_multi.json 与 badcase 归因表
"""
