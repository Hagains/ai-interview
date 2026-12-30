# 跨库 + LLM Wiki：每天 5–6 小时排期与目录结构

> 起点：2026-12-29（D8），与 `每日计划.md` W2（D8–D14）并行不冲突。
> 原则：**不破坏已跑通的单库链路和 10 题评测**，新代码全部放在新增目录里。

## 一、现有 5 份文档（全在 `projects/rag_demo/data/raw/`）

| 文件 | 大小 | 主题 | 划入模拟库 |
|---|---|---|---|
| `01_星河智能室内环境监测仪使用说明.txt` | 2.3K | 设备功能、按键、出厂设置、离线缓存、报警阈值 | **kb_device**（设备与使用） |
| `02_传感器选型与接线FAQ.txt` | 2.2K | 传感器型号、J2 排针脚位、预热时间 | **kb_device** |
| `03_云枢物联平台接入步骤.txt` | 2.2K | 配网、平台绑定、历史曲线保留天数 | **kb_platform**（平台接入） |
| `04_常见故障排查手册.txt` | 2.4K | 故障现象与排查、明确不提供主控板级维修 | **kb_service**（售后与故障） |
| `05_售后与参数规格表.txt` | 2.1K | 继电器负载、参数规格、明确不提供售后热线 | **kb_service** |

3 个库是**模拟业务域**（设备 / 平台 / 售后），等老师给出真实分库维度后，只改 `kb_id` 映射和路由规则，检索融合代码不用动。

## 二、目录结构（在 `rag_demo` 上扩展）

```text
projects/rag_demo/
├── config.py / llm_client.py            [已有] 本地 Qwen 配置与调用
├── chunker.py / embed_store.py          [已有] 切分 + 嵌入建库
├── retriever.py / reranker.py           [已有] 粗筛 Top10 + 精排 Top3
├── generator.py / evaluate.py           [已有] 生成 + 单库评测（保持不动）
├── api/                                 [新增·阶段0] FastAPI 服务层
│   ├── __init__.py
│   ├── main.py                          # app 实例 + /health /query /ingest /lint
│   └── schemas.py                       # Pydantic 请求/响应模型
├── multi_kb/                            [新增·阶段1] 多路知识库
│   ├── __init__.py
│   ├── router.py                        # 库路由（规则 + LLM 兜底）
│   ├── store.py                         # 按 kb_id 管理 3 个 collection
│   └── fuse.py                          # RRF 融合 1/(60+rank)
├── wiki/                                [新增·阶段2/3] LLM Wiki
│   ├── __init__.py
│   ├── schema.py                        # 条目 Schema 与校验
│   ├── ingest.py                        # 原始文档 → 结构化条目
│   └── lint.py                          # 缺出处 / 跨库矛盾 / 时效巡检
├── data/
│   ├── raw/                             [已有] 5 份 txt
│   ├── chunks.json / milvus.db / golden_questions.json / eval_results.json  [已有·基线]
│   ├── kb/                              [新增] 每库独立切分结果
│   │   ├── kb_device_chunks.json
│   │   ├── kb_platform_chunks.json
│   │   └── kb_service_chunks.json
│   ├── wiki_entries.json                [新增] Wiki 条目
│   └── lint_report.json                 [新增] 巡检报告
└── evaluate_multi.py                    [新增·阶段4] 跨库评测 + 路由准确率/串库率
```

**为什么不动原 `chunks.json` / `milvus.db`**：那是已跑出四项满分的基线，留着做对照；新代码读 `data/kb/` 建独立 collection，互不干扰。

## 三、每天 5–6 小时怎么分

| 时间块 | 时长 | 干什么 |
|---|---|---|
| 第 1 块 | 1.5h | 看当天 `每日计划.md` 的文档 + 自己敲代码（FastAPI/Pydantic/MySQL/Docker） |
| 第 2 块 | 2.5h | 项目主线：按顺序写 `api/` → `multi_kb/` → `wiki/` |
| 第 3 块 | 1h | 跑通验收 + 手写 `notes/D0X.md` + git commit |
| 第 4 块 | 0.5h | 自测三问答完；有疑问攒着问老师/后端 |

## 四、逐日排期（12.29 起，两周落地阶段 0–4）

| 日期 | 每日计划 | 项目主线（2.5h） | 当天验收 |
|---|---|---|---|
| **12.29 D8** | FastAPI First Steps | 建 `api/main.py`，写 `GET /health`、`POST /query` 假数据 | `uvicorn api.main:app --reload`，`/docs` 点通返回 200 |
| **12.30 D9** | Pydantic Body/校验 | `api/schemas.py` 定 `QueryRequest/QueryResponse`，空问题 422 | 传空字符串返回统一错误 JSON |
| **12.31 D10** | 依赖注入/异步/上传 | `/query` 接入已有 `generator`，实调本地 Qwen | POST 一个问题，返回带出处的真答案 |
| **1.1 D11** | MySQL + SQL 基础 | 5 份文档按 3 个库切分，写 `data/kb/*_chunks.json` | 3 个文件总块数与原 38 块一致 |
| **1.2 D12** | FastAPI + MySQL | `multi_kb/store.py`：按 `kb_id` 建 3 个 collection 并写入 | 3 个库分别检索，各自返回 Top10 |
| **1.3 D13** | Redis 基础 | `multi_kb/router.py`：关键词/元数据规则选库 + LLM 兜底 | 设备类问题只选 kb_device，跨库题选 2 个库 |
| **1.4 D14** | Docker + W2 复盘 | `multi_kb/fuse.py`：RRF 融合 + 精排 Top3，接入 `/query` | 跨库问题答案来自两库，出处标注正确 |
| **1.5 D15** | LLM API + Prompt | `wiki/schema.py` + `wiki/ingest.py` 第一版，编译 kb_device | 生成 10 条 Wiki 条目，出处可反查块号 |
| **1.6 D16** | Prompt 优化 | 其余两库 Ingest，补全 `wiki_entries.json` | 全库条目无编造事实，字段齐全 |
| **1.7 D17** | 周日缓冲/补进度 | 整理 `evaluate_multi.py` 框架，黄金集加 `target_kb` | 30 题格式校验通过 |
| **1.8 D18** | 按计划 | `wiki/lint.py`：结构校验 + 跨库矛盾检测 | 造 2 条冲突条目能被扫出并标出处 |
| **1.9 D19** | 按计划 | 跑 30 题跨库评测，输出路由准确率/串库率 | 生成 `data/eval_results_multi.json` |
| **1.10 D20** | FastAPI SSE | badcase 归因 + 调参（路由规则、RRF 常数、Prompt） | 出一页 badcase 归因表 |
| **1.11 D21** | 按计划 | `Dockerfile` + 给 Java 同事的对接 README + 阶段总结 | 一条命令起服务，`/docs` 契约可交付 |

## 五、今天第一步（就现在）

1. 在 `projects/rag_demo/` 下建 `api/` 文件夹和 `__init__.py`
2. 手写 `api/main.py`（照腾讯云那篇教程的骨架，换成 `/health`）
3. 命令行跑 `E:/anaconda/envs/ai-app/python.exe -m uvicorn api.main:app --reload`
4. 浏览器开 `http://127.0.0.1:8000/docs`，点 `GET /health` 的 Try it out → Execute，看到 `{"status":"ok"}` 就收工
5. 写 `notes/D08.md`，commit `day08: feat(fastapi) health + swagger`

**别一次铺到跨库**：今天只做第 1 块和第 2 块的前 20 分钟，把服务跑起来比什么都重要。
