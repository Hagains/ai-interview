# ai-interview

AI 应用开发学习与项目实战仓库：从 RAG 基础到评测驱动优化，全链路本地可复现。

## 主项目：本地离线 RAG 文档问答系统（Bank RAG + LLM Wiki）

`projects/rag_demo/` 是一套 **全链路本地部署** 的 RAG 知识库问答系统：数据清洗、切分、向量化入库、Wiki 编译、检索优化、生成评测、HTTP 服务全部在本机完成，模型权重、向量库、公开评测集均不进仓库。

- **语料**：Bank RAG Benchmark 100 份 PDF（265 页，公开评测集，CC BY 4.0）
- **数据工程**：逐页抽取 + 正则清洗（剔除 532 行页眉页脚）→ 按页 150 字 / 重叠 30 切 **2050 块**，每块带 `doc_id / page / pdf_file`，页码 100% 可溯源
- **向量库**：Milvus Lite（`COSINE + FLAT`），`BAAI/bge-small-zh-v1.5` 512 维
- **LLM Wiki**：200 块页均衡子集编译 **209 条结构化条目**（`title / summary / facts`），7B Q4 快编 + 35B 关键复核，出处字段代码强写、事实 Lint 数字硬核对
- **检索**：规则查询拆分 → 多路粗筛 + 属地/范围/年份元数据加权 → RRF(k=60) 融合 → `BAAI/bge-reranker-base` 精排 Top10
- **生成**：本地 35B（Strata）为主生成，答案标 `【Axx 第N页】`，页码硬校验零幻觉页码；V4 修正拒答边界
- **服务**：FastAPI `/health` + `/query`（真实链路，Pydantic 契约 + 统一 422），`/ingest` `/lint` 暂无（501）
- **评测**：40 题（5 类各 8），V1→V2→V3 检索优化 + 40 题生成端闭环 + V4 badcase 复测

### 关键指标（全部本地实测）

| 环节 | 指标 | 结果 |
|---|---|---:|
| 检索 | Recall@10（V1 → V2 → V3） | 0.750 → 0.800 → **0.825** |
| 检索 | MRR@3（V3） | 0.425 |
| 检索 | 无关题安全拒答 / 引用完整性 | 1.000 / 1.000 |
| Wiki | Lint 通过率（209 条 active） | 1.000 |
| 生成 | 页码硬校验（零幻觉页码） | 1.000 |
| 生成 | 答案页码溯源（有标注 13 题） | 1.000 |
| 生成 | 应答题不误拒率（V3 全量 32 题） | 0.875 |
| V4 | 9 个 badcase 复测修复 | **8 / 9**（3 提示词 + 5 评测口径） |

> 模型对比：35B 约 38.3 s/块（4470 MiB 显存）vs 7B Q4 约 1.8 s/块（4793 MiB），JSON / Schema 通过率均 100%；7B 初编 Lint 97.8%，35B 复核 4/4 采纳后最终 100%。

## 目录结构

```
ai-interview/
├── README.md
├── notes/                       # 学习笔记与面试材料
│   ├── 项目全链路精读手册.md      # 模块分层 / 数据流 / 逐环节精读 / 面试追问
│   ├── 项目不足与面试就绪度.md    # 真实进度、不足清单、可讲/不可讲边界
│   ├── 踩坑记录.md               # 现象 → 原因 → 改法 → 怎么防
│   ├── leetcode_30_题单.md       # 30 天算法题单（含 3 道项目自命题）
│   └── algo_30/practice.py      # 本地带测评集练习包
├── projects/rag_demo/           # 主项目
│   ├── README.md                # 详细设计文档（Step1–6 基线与主线）
│   ├── bank_pipeline/           # Bank RAG 离线管线：清洗/切分/向量化/子集/Wiki 编译/复核/评测
│   ├── wiki/                    # LLM Wiki：解析 / Schema / Lint / 双路 RRF 查询
│   ├── multi_kb/                # 跨文件 RRF 融合（fuse 已实现；store/router 为骨架）
│   ├── api/                     # FastAPI 真实链路（/health / /query）
│   ├── chunker.py / embed_store.py / retriever.py / reranker.py / generator.py
│   ├── evaluate.py              # 单库 RAG 10 题黄金集评测
│   └── data/                    # 产物（公开评测集派生数据入库；向量库/权重/原始语料 gitignore）
├── exercises/                   # Python 基础复习与对拍
└── blog/                        # 学习记录
```

## 已实现 / 设计骨架（真实边界）

| 状态 | 内容 |
|---|---|
| ✅ 已跑通 | 全量 2050 块向量库、200 块子集 Wiki 编译（7B+35B 复核）、V1→V3 检索优化、40 题生成端闭环、V4 拒答边界、跨文件 RRF、Wiki×原文双路 RRF、FastAPI `/health` `/query` |
| 🧩 设计骨架（TODO） | `multi_kb/store.py`（按 kb_id 分库检索）、`multi_kb/router.py`（库路由 + `user_visible_kb_ids` 权限过滤）、`evaluate_multi.py`（路由准确率 / 串库率 / 跨库召回）、`/ingest` `/lint` HTTP 接口 |

跨知识库路线：路由 → 权限交集 → 每库独立 Top10 → RRF 融合 → 统一精排 → 带出处生成；融合器 `multi_kb/fuse.py` 已通用，增量在路由、隔离与评测，不在重造检索。

## 快速开始（本地部署）

```powershell
# 1. 启动本地 35B（127.0.0.1:8080，OpenAI 兼容）
#    config.py 中 ACTIVE="local"，全链路不调用在线模型
# 2. 离线管线（在 projects/rag_demo 目录执行）
python bank_pipeline/prepare.py                 # PDF → txt → chunks
python bank_pipeline/build_rag_store.py         # 向量入库
python bank_pipeline/select_subset.py --target 200
python bank_pipeline/compile_wiki.py --subset --backend llamacpp
python bank_pipeline/review_with_35b.py         # 35B 复核可疑条目
# 3. 评测
python bank_pipeline/evaluate_bank_v3.py        # 40 题检索评测
python bank_pipeline/evaluate_bank_answer.py    # 40 题生成端闭环
python bank_pipeline/evaluate_bank_v4.py        # 9 个 badcase 复测
# 4. 服务
python -m uvicorn api.main:app --port 8000      # /docs 可交互
```

> 注意：Milvus Lite 的 `milvus.db` 单进程独占文件锁，服务常驻时不要再跑离线评测脚本。

## 本地化与隐私

- 全链路 `127.0.0.1`：嵌入模型、向量库、重排模型、生成模型均在本机，无在线 API 调用
- 模型权重（`*.gguf`）、向量库（`milvus.db`）、公开评测集原始 PDF 均在 `.gitignore`，不随仓库分发
- 个人项目原始数据已移出仓库并重写提交历史，公开仓库不含个人身份与原始文档内容
