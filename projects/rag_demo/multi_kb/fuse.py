# -*- coding: utf-8 -*-
"""RRF 倒数排名融合（跨文件 / 跨知识库的核心一步）。

为什么不能把各文件算出来的余弦分数直接比大小：
  每份文件内部的候选分布不同，分数只在本文件内可比，跨文件直接比会偏向
  某一份措辞更贴合问题的文档，把另一份里的关键块挤掉。
RRF 只看「名次」不看「分数」：每份文件各自排 Top10，第 rank 名贡献 1/(60+rank)，
同一块被多份文件同时捞到就累加，分数高的排前面。

运行方式：被 cross_file_qa.py 调用，可单独 import rrf_fuse 测试。
"""

RRF_K = 60  # 常数，越大越淡化头部名次的差距，业内常用 60


def rrf_fuse(per_group_results, k=RRF_K):
    """
    输入：{"文件名A": [候选dict...], "文件名B": [候选dict...]}
    输出：按 RRF 总分降序的候选列表，每项保留原字段 + rrf_score + rrf_groups
    """
    total = {}   # chunk_id -> 累计分
    meta = {}    # chunk_id -> 原始候选信息（第一次出现时记录）
    for group_name, items in per_group_results.items():
        for rank, item in enumerate(items, start=1):  # rank 从 1 开始
            cid = item["chunk_id"]
            total[cid] = total.get(cid, 0.0) + 1.0 / (k + rank)
            if cid not in meta:
                meta[cid] = dict(item)
                meta[cid]["rrf_groups"] = []
            meta[cid]["rrf_groups"].append(group_name)

    fused = []
    for cid, score in total.items():
        item = dict(meta[cid])
        item["rrf_score"] = round(score, 6)
        fused.append(item)
    fused.sort(key=lambda x: x["rrf_score"], reverse=True)
    return fused


if __name__ == "__main__":
    demo = {
        "任务书.txt": [{"chunk_id": "A#1"}, {"chunk_id": "B#1"}],
        "开题报告.txt": [{"chunk_id": "B#1"}, {"chunk_id": "C#2"}],
    }
    for x in rrf_fuse(demo):
        print(x["chunk_id"], x["rrf_score"], x["rrf_groups"])
