# 本地离线 RAG 文档问答系统（rag_demo）

基于本地大模型 + Milvus Lite + Cross-encoder 精排的文档问答系统。全流程离线运行，数据不出本机；覆盖 RAG 六大环节（切分 → 嵌入建库 → 粗筛 → 精排 → 生成 → 评测），并进一步做了 LLM Wiki 编译、跨文件 RRF、Bank RAG Benchmark 评测驱动优化与 FastAPI 服务化。

- **嵌入模型**：`BAAI/bge-small-zh-v1.5`（512 维，归一化）
- **向量库**：Milvus Lite（COSINE + FLAT，显式 schema）
- **重排模型**：`BAAI/bge-reranker-base`（Cross-encoder，输出相关性 logit）
- **生成模型**：本地 35B `qwen4-35b-a3b-compact`（主生成 / 复核）；本地 7B Q4 `Qwen2.5-7B-Instruct`（llama.cpp Vulkan，快编）
- **语料**：
  - 基线：`data/raw/` 下 5 篇脱敏虚构文档（星河智能室内环境监测仪相关），切出 38 块（Step 1–6 演示）
  - 主线：Bank RAG Benchmark 100 份 PDF（265 页，公开评测集）→ 2050 块 + 209 条 Wiki（原始 PDF 不随仓库分发）

> 主线说明、关键指标与真实进度另见仓库根 `README.md` 与 `notes/项目全链路精读手册.md`。

---

## 0. 端到端数据流总览

```mermaid
flowchart TD
    subgraph OFFLINE["离线建库（只跑一次）"]
        A["data/raw/*.txt<br/>5 篇原始文档"] --> B["Step 1 切分<br/>chunker.py"]
        B --> C["data/chunks.json<br/>38 块"]
        C --> D["Step 2 嵌入建库<br/>embed_store.py"]
        D --> E[("data/milvus.db<br/>38 条 512 维向量 + 原文 + 出处")]
    end
    subgraph ONLINE["在线问答（每次提问）"]
        Q["用户问题"] --> F["Step 3 粗筛<br/>retriever.py"]
        E --> F
        F --> G["Top10 候选（余弦 ≥ 0.43）"]
        G --> H["Step 4 精排<br/>reranker.py"]
        H --> I["Top3 候选（logit 降序）"]
        I --> J["Step 5 生成<br/>generator.py + llm_client.py"]
        Q --> J
        J --> K["data/answers.json<br/>带出处的回答 / 拒答"]
    end
    K --> L["Step 6 评测<br/>evaluate.py（30 题黄金集）"]
    L -->|"badcase 调 0.43 / 切片 / 有无 Rerank"| B
```

**核心分工**：粗筛保「不漏」（快、全），精排保「排得准」（慢、准），System Prompt 保「不编造」（无答案就拒答）。

---

## 当前主线：Bank RAG + LLM Wiki + FastAPI

> Step 1–6 是最初的 38 块小基线，用来把 RAG 每个环节讲清楚；当前主线已换成 Bank RAG Benchmark 的 100 份 PDF 与 LLM Wiki 质量治理。

### 数据流（离线）

```mermaid
flowchart LR
    A["100 份 PDF<br/>265 页"] -->|"prepare.py<br/>逐页清洗 + 按页 150/30 切块"| B["chunks.json<br/>2050 块"]
    B -->|"build_rag_store.py<br/>bge 512 维"| C[("milvus.db<br/>2050 条 COSINE+FLAT")]
    B -->|"select_subset.py<br/>页均衡 200 块"| D["subset_chunk_ids.json"]
    D -->|"compile_wiki.py<br/>7B Q4 快编 + 强制 JSON"| E["wiki_entries.json<br/>209 条"]
    E -->|"wiki/lint.py + 35B 复核"| F["Lint 100%<br/>209 active"]
```

**4 条防幻觉契约**：`wiki_id = chunk_id` 全局唯一；`chunk_ids / source / page` 由代码强写、不信任模型；`load_entries` 出处闸门（反查不到原文就丢弃）；Lint 数字硬核对 + 归一化 2-gram 覆盖率 ≥ 30%。

### 检索优化 V1 → V3（同一 40 题，种子 42）

| 版本 | 做法 | Recall@10 | MRR@3 | 无关题安全拒答 |
|---|---|---:|---:|---:|
| V1 | bge 向量粗筛 Top10 | 0.750 | 0.383 | 0.333 |
| V2 | 粗筛 Top50 + 元数据加权 + rerank Top10 | 0.800 | 0.421 | 1.000 |
| V3 | 查询拆分多路 + RRF(k=60) + 加权 + rerank | **0.825** | **0.425** | **1.000** |

- 查询拆分：`split_question` 按标点切分句，保留含疑问线索的子句（1~4 路），原问题始终作一路兜底
- 元数据加权：`meta_bonus` 按 pdf_file 的属地（成都 / 上海 / 苏州）、全国范围、年份匹配加减分
- RRF：`score(c) = Σ 1/(k + rank_i(c))`，k=60，只看名次不看分数，天然处理多路量纲问题

### 生成端闭环 + V4 拒答边界

- `evaluate_bank_answer.py`：V3 检索 Top10 → 按 `chunk_id` 挂 Wiki 导航摘要（仅定位、不作依据）→ 35B 主生成要求 `【Axx 第N页】` → 页码硬校验（答案引用页码必须来自命中块）
- 40 题结果：页码硬校验 1.000、检索引用完整性 1.000、答案页码溯源 1.000（有标注 13 题）、答案引用率 0.825、应答题不误拒率 0.875、应拒题正确拒答率 0.375
- 9 个 badcase 全在拒答边界：`evaluate_bank_v4.py` 只改生成端提示词 + 评测口径（检索层 / 向量库 / RRF 参数不动），复测 **8/9 修复**——3 题提示词修复（允许跨文件综合归纳与对比），5 题口径修正（「拒绝并说明」「要求补充信息」属业务拒绝，不是资料不足拒答）；剩 BF-046 是真实资料缺口

### FastAPI 服务

```powershell
python -m uvicorn api.main:app --port 8000   # 接口文档 http://127.0.0.1:8000/docs
```

| 接口 | 状态 | 说明 |
|---|---|---|
| `GET /health` | ✅ | 向量库 / Wiki 条目 / 本地模型可达性 |
| `POST /query` | ✅ | V3 检索 + Wiki 导航 + 35B 生成 + 页码硬校验，返回引用与非法页码 |
| `POST /ingest` `/lint` | 501 | 数据契约已定义，当前走离线管线 |

- `lifespan` 启动时一次性加载 Milvus 连接、bge、Cross-encoder、35B 客户端与 Wiki 反查表（单例，不每请求重载）
- `/query` 用普通 `def` 而不是 `async def`：检索与阻塞式 HTTP 调模型交给 FastAPI 线程池
- Milvus Lite 的 `milvus.db` 单进程独占文件锁：服务常驻时不要同时跑离线评测脚本

### 已知未完成（设计骨架）

`multi_kb/store.py`（按 kb_id 分库检索）、`multi_kb/router.py`（规则 + LLM 库路由、`user_visible_kb_ids` 权限过滤）、`evaluate_multi.py`（路由准确率 / 串库率 / 跨库召回）仍是 TODO；已跑通的是跨文件 RRF 与多路查询 RRF。

---

## Step 1 切分（chunker.py）

把长文切成能独立检索的语义片段，同时保留出处元数据。

```mermaid
flowchart TD
    A["raw/*.txt<br/>按文件名排序遍历"] --> B["clean_text<br/>逐行 strip + 去空行 + 用换行拼回"]
    B --> C["split_text<br/>size=150, overlap=30<br/>step = size - overlap = 120"]
    C --> D["for start in range(0, len(text), step)<br/>piece = text[start:start+size]"]
    D --> E{"len(chunks) >= 2<br/>且 尾块 < overlap ?"}
    E -->|是| F["pop() 丢弃碎尾巴<br/>（已完整落在上一块重叠区）"]
    E -->|否| G["保留尾块"]
    F --> H["打包每块 dict<br/>chunk_id / source / index / text / chars"]
    G --> H
    H --> I[("data/chunks.json<br/>38 块，最短 61 字")]
```

| 项 | 值 |
|---|---|
| 输入 | `data/raw/*.txt` |
| 输出 | `data/chunks.json`（38 块） |
| 窗口 / 重叠 / 步长 | 150 字 / 30 字 / 120 字 |
| 碎尾巴规则 | `len(chunks) >= 2 and len(chunks[-1]) < overlap` → `pop()` |

**为什么这么做**：重叠 30 字避免句子被窗口劈断；不足 30 字的尾块一定被上一块的重叠区覆盖，丢掉不丢信息；`source` / `chunk_id` / `index` 不参与向量化，只用于回答时标出处。

---

## Step 2 嵌入建库（embed_store.py）

把每块正文压成 512 维向量，和原文、出处一起存进 Milvus Lite。

```mermaid
flowchart TD
    A["import 之前先设<br/>HF_ENDPOINT / HF_HUB_DISABLE_XET"] --> B["load_chunks<br/>读 chunks.json"]
    B --> C["texts = [c['text'] for c in chunks]<br/>只送正文，元数据不参与编码"]
    C --> D["get_embed_model() 单例<br/>BAAI/bge-small-zh-v1.5"]
    D --> E["encode(texts, normalize_embeddings=True)<br/>38 × 512 维，余弦 = 点积"]
    E --> F["MilvusClient(uri=data/milvus.db)"]
    F --> G{"has_collection ?"}
    G -->|是| H["drop_collection（重跑清旧表）"]
    G -->|否| I["跳过"]
    H --> J["create_schema(auto_id=False,<br/>enable_dynamic_field=False)"]
    I --> J
    J --> K["add_field 7 列<br/>id INT64 主键 / vector FLOAT_VECTOR dim=512<br/>text VARCHAR 4096 / source 256 / chunk_id 256<br/>index INT64 / chars INT64"]
    K --> L["prepare_index_params<br/>COSINE + FLAT（精确搜索）"]
    L --> M["create_collection"]
    M --> N["rows = [dict 列表]<br/>字段名逐一对应 schema"]
    N --> O["insert(data=rows)"]
    O --> P["load_collection<br/>不 load 不能 search"]
    P --> Q[("data/milvus.db")]
    D --> R["embed_query(question)<br/>复用同一单例，返回 512 维向量"]
```

**三条硬规矩**：环境变量必须在 `sentence_transformers` import 之前；问题和文档必须**同一个嵌入模型**（换模型必须删库重建，语义空间不一致）；`insert` 后必须 `load_collection`。

---

## Step 3 粗筛（retriever.py）

把问题也编成向量，找出「可能藏著答案」的候选片段，不做回答。

```mermaid
flowchart TD
    A["query"] --> B["embed_query(query)<br/>复用 Step 2 同一模型"]
    B --> C["q_vec 512 维归一化向量"]
    C --> D["get_client() 单例<br/>首次连接 + load_collection 一次"]
    D --> E["client.search(..., data=[q_vec.tolist()],<br/>limit=10, output_fields=[text,source,<br/>chunk_id,index,chars], COSINE)[0]"]
    E --> F["[0] 拆掉外层：批量查询按问题分组<br/>data 传 1 条 → 外层长度 1"]
    F --> G["for hit in hits:<br/>score = hit['distance']（越大越像）"]
    G --> H{"score < MIN_SCORE<br/>0.43 ?"}
    H -->|是| I["continue 丢弃"]
    H -->|否| J["整理成 dict<br/>chunk_id / source / index / text / chars / score"]
    I --> K["Top10 候选（实际可能少于 10 或 0 条）"]
    J --> K
```

**顺序**：先 `limit=10` 取 Top10，**再**在 Python 循环里卡 `0.43`（Milvus 不支持按分数阈值拦截）。`0.43` 只能挡完全无关，挡不住「词面像但没答案」——实测「主控板级维修流程是什么？」Top1 得 `0.6055`，命中的恰是写着「本手册不提供该流程」那块。

**单例原因**：每次 `new MilvusClient()` + `close()` 在 30 题评测下触发 gRPC `Too many pings / ENHANCE_YOUR_CALM`，改为模块级 `get_client()` 后全进程只连一次。

---

## Step 4 精排（reranker.py）

把问题和候选块**拼成对**送进 Cross-encoder，逐词交互判断「这段能不能回答这问题」。

```mermaid
flowchart TD
    A["query + candidates（Step 3 的 Top10）"] --> B{"candidates 为空 ?"}
    B -->|是| C["return []<br/>短路：不加载 1GB 模型、不调 predict"]
    B -->|否| D["pairs = [(query, c['text']) for c in candidates]<br/>只送正文，不送 source/chunk_id"]
    D --> E["get_model() 懒加载 + 缓存<br/>CrossEncoder('BAAI/bge-reranker-base')"]
    E --> F["scores = model.predict(pairs)<br/>10 对相关性 logit（可正可负）"]
    F --> G["zip(candidates, scores)<br/>item = dict(c) + rerank_score<br/>不改 Step 3 原始 dict"]
    G --> H["sort(key=rerank_score, reverse=True)"]
    H --> I["return scored[:TOP_N=3]"]
```

**两段式理由**：Step 3 的块向量只依赖文本、能离线预存；Step 4 的分数同时依赖问题和块，每来新问题都得重算，所以只能放在粗筛之后处理少量候选。`rerank_score` 是另一套量纲，**不能沿用 `0.43`**；精排只排相对相关性，不判断是否真有答案。

实测「主控板级维修流程是什么？」：粗筛误命中 cos `0.6055` 被压到 `0.1296`，`04_常见故障排查手册#6` 升到 Top1（logit `0.9887`）。

---

## Step 5 生成（generator.py + llm_client.py）

把 Top3 拼成参考资料，用 System Prompt 约束「只依据资料、无则拒答、标出处」，交给本地大模型作答并落盘。

```mermaid
flowchart TD
    A["question"] --> B["retrieve(question)<br/>Step 3"]
    B --> C["rerank(question, candidates)<br/>Step 4"]
    C --> D["build_context(top3)<br/>拼文件名 + 块号 + 正文"]
    D --> E["SYSTEM_PROMPT<br/>只依据资料 / 无则拒答 / 标出处"]
    E --> F["LLMClient.ask(question, context,<br/>system_prompt=SYSTEM_PROMPT)"]
    A --> F
    F --> G["POST http://127.0.0.1:8080/v1/chat/completions<br/>qwen4-35b-a3b-compact, temperature=0.2"]
    G --> H["answer + sources 落盘<br/>data/answers.json"]
```

**实测三问**（本地 Strata，RTX 4050 6GB，约 3.3 字/秒）：

| 问题 | 结果 |
|---|---|
| 默认气体报警阈值是多少？ | 答出 800 ppm / 100 ppm / 明火即报警，附三块出处 |
| 主控板级维修流程是什么？ | 精排 Top1 达 0.9887，仍按 System Prompt 拒答 ✅ |
| 2027年考研国家线是多少？ | 粗筛为空，直接拒答、未调大模型 ✅ |

---

## Step 6 评测指标（evaluate.py）

30 题黄金集（20 可答 + 10 应拒）逐题标注「答案块编号 / 是否应拒答」，复用 `answer()` 跑完整链路，分层打分并驱动调参。

```mermaid
flowchart TD
    A["30 题黄金集<br/>20 可答 + 10 应拒<br/>标答案块 / 应拒标志"] --> B["复用 generator.answer()<br/>跑完整 Step 3–5"]
    B --> C["逐题落盘<br/>预期出处 / 粗筛召回 / 精排 Top3 / 回答 / 是否拒答"]
    C --> D["检索层<br/>Recall@10 / Recall@3 / MRR@3"]
    C --> E["生成层<br/>安全拒答率 / 答案准确率 / 出处准确率"]
    C --> F["工程层<br/>单题延迟 / token 成本 / 稳定性"]
    D --> G["Badcase 复盘"]
    E --> G
    F --> G
    G -->|"调 0.43 阈值 / 切片窗口 / 有无 Rerank"| A
```

### 6.1 检索层：Recall 到底数什么

**Recall（召回率）=「该找出来的，找出来多少」。分母永远是 20 道可答题（不是 38 块、也不是 10 个候选），@K 只表示每题允许看的候选窗口大小，分子是「命中题数」而不是「命中块数」。**

每题各自跑一次检索、各自拿到一份 Top10，只问一个是非题：

```python
gold in [h["chunk_id"] for h in hits]   # 出现 True 记 1，否则 False 记 0
```

20 道题各记一次 0/1，加起来就是分子（最多 20）。`Recall@10 = 18/20 = 90%` 读作「20 道该答的题里，有 18 道题预先标好的答案块落进了各自那份 Top10」。**不能把 20 份 Top10 摊平成 200 块混着数**——同一块可能重复出现在多份 Top10 里，也可能出现别题的答案块，会串题、分子甚至超过 20。

| 指标 | 怎么算 | 管什么 |
|---|---|---|
| **Recall@10** | 粗筛 Top10 中含答案块的题数 ÷ 20 | **整条链路的上限**：粗筛漏了，精排和生成都救不回 |
| **Recall@3** | 精排 Top3 中含答案块的题数 ÷ 20 | 真正喂给大模型的三块够不够 |
| **MRR@3** | 每题取「正确块名次倒数」再平均：第 1 得 1、第 2 得 0.5、第 3 得 0.33、没进得 0 | 证明 Step 4 不只是捞到，还把对的排得更靠前 |
| **Precision@10**（对照） | 一份 Top10 里真相关的块数 ÷ 10（**数块，不数题**） | 粗筛追 Recall 保不漏，精排追 Precision 保不脏 |

**MRR 只吃「名次」，不吃分数**；名次由哪一层排出，就用哪一层的 MRR 评哪一层：算在精排 Top3 上按 `rerank_score`（logit）排的名次，算在粗筛上按余弦 `hit["distance"]` 排的名次。两者量纲不能混，但位次可直接对比，差值就是重排带来的提升。

### 6.2 生成层：答案对不对、有没有编、引用可不可信

| 指标 | 怎么算 / 怎么判 | 管什么 |
|---|---|---|
| **答案准确率** | 可答题中命中标准答案关键事实（如 `800 ppm` / `100 ppm` / 明火即报警）的比例 | 事实对不对 |
| **忠实度（Faithfulness）** | 逐句检查回答里的每个事实断言，是否都能在 Top3 参考块里找到原文支撑；`忠实度 = 1 − 幻觉率` | **有没有资料外编造（幻觉的直接度量）** |
| **安全拒答率** | 10 道应拒题（完全无关 + 资料明确不提供）中正确拒答的比例 | **安全底线，比答对率更优先**：宁可拒答也不能编 |
| **出处准确率** | 回答标注的「依据《xxx》第 N 块」是否真是撑起答案的来源 | 引用可不可信、答案能不能核验 |

**答案准确率 ≠ 忠实度，必须配对看**：蒙对但资料没写（准确率过、忠实度不过）不算数；全是原文但答非所问（忠实度过、准确率不过）也不算数。实测第一问顺带提到的「60 秒预热」「阈值可通过面板菜单修改」都在参考块里，属于忠实；若模型自己补一句「建议每半年校准探头」，即为幻觉。出处两种典型错误是「引错块」（答案来自 `#4` 却标词面像的 `#1`）和「虚构出处」（标了未进 Top3 的块或不存在的文件名）。

**判定方式**：与 Recall 不同，这几项没有自动公式——人工逐句核对，或用一个强模型当裁判（LLM-as-a-judge）比对「这句能否在参考资料中找到依据」。

### 6.3 工程层：能不能上线、成本可不可控

- **单题延迟**：`检索（毫秒级）+ CPU 精排（1–2 秒）+ GPU 生成（绝大部分）`。本地实测 96 字约 29.3 秒（约 3.3 字/秒），30 题约 15 分钟；决定是否上 SSE 流式输出。
- **token 成本**：`system prompt + Top3 参考资料 + 问题` 的输入 token × 单价 + 输出 token × 单价。本地模型边际成本≈电费，云端按量计费；这也是 Step 4 只取 Top3 不取 Top10 的原因之一（省 token、少噪声）。
- **稳定性**：同题重跑 3 次结果是否一致。`temperature=0.2` 有轻微波动；若某题三次里两次拒答一次乱答，说明拒答边界没兜住。

### 6.4 哪些指标与幻觉有关

| 关系 | 指标 | 理由 |
|---|---|---|
| **直接** | 忠实度 | 定义就是「有没有资料外编造」，即 1 − 幻觉率 |
| **闸门** | 安全拒答率 | 没答案就拒答，从源头挡住「硬答 = 编造」 |
| **配对** | 答案准确率 | 必须和忠实度同时过，才算真的答对 |
| **间接** | 出处准确率 / 稳定性 | 引错或虚构出处让答案无法核验；结果飘忽说明约束不稳 |
| **无关** | 单题延迟 / token 成本 | 纯工程指标，只管上线与成本 |

**调参本质**：调 `0.43` 是在召回率与拒答率之间权衡——拉高会把措辞不同但真相关的块滤掉（Recall 掉、该答也拒），拉低则词面像的噪声涌入（容易诱发编造）。

**面试一句话**：分层评测，检索看 Recall 保不漏、MRR 看排得准不准；生成看安全拒答率和忠实度，出处保可核验；再用 badcase 反推切片和阈值。

---

## Wiki × RAG 接通（wiki/query.py，链路 A）

上面的 Step 1–6 是「5 篇虚构文档 → Milvus 单库 RAG」基线；`wiki/` 是「3 份业务 docx 文档（示例数据，原始内容不随仓库分发）→ 74 块原文 → 74 条 Wiki 条目」的编译链路。两者原来各跑各的，`wiki/query.py` 用同一个 `chunk_id` 空间把它们接成一条链路：

```mermaid
flowchart TD
    Q["用户问题"] --> A["路 A：Wiki 条目检索<br/>title+summary+facts 向量 Top10"]
    Q --> B["路 B：原文块按文件检索<br/>cross_file_qa.py，每份文件各 Top10"]
    A --> C["RRF 融合<br/>multi_kb/fuse.py"]
    B --> C
    C --> D["凭 chunk_ids 反查回原文块<br/>挂上对应 Wiki 条目"]
    D --> E["Cross-encoder 精排 Top5<br/>reranker.py"]
    E --> F["参考资料 = Wiki 摘录 + 原文正文<br/>只以原文为准"]
    Q --> G["本地 Qwen 生成<br/>带双层出处 / 无则拒答"]
    F --> G
```

**三句话讲清分工**：Wiki 是「结构化导航层」（术语浓缩、消歧快），原文是「唯一事实依据」（凭 `chunk_ids` 强制反查，防幻觉回写），两路共用同一个 bge 模型和 `chunk_id` 空间所以能直接 RRF 融合，再统一走精排和生成。

```powershell
& "E:\anaconda\envs\ai-app\python.exe" "C:/Users/18462/Desktop/春招实习/ai-interview/projects/rag_demo/wiki/query.py" --retrieve-only
& "E:\anaconda\envs\ai-app\python.exe" "C:/Users/18462/Desktop/春招实习/ai-interview/projects/rag_demo/wiki/query.py"
```

产物：`data/wiki_entry_vectors.json`（条目向量缓存）、`data/wiki_rag_answers.json`（带双层出处的回答）。

**已知 badcase**：复合提问（如「文档规定了什么主题？又列出了哪些模块？」）中，单条向量被前半句主导，后半问相关块余弦仅 0.33、排不进该文件 Top10，导致后半问被拒答。下一步可做查询拆分/改写，把复合问题拆成子问题分别检索再融合。

## 运行方式

```powershell
& "E:\anaconda\envs\ai-app\python.exe" "C:/Users/18462/Desktop/春招实习/ai-interview/projects/rag_demo/chunker.py"
& "E:\anaconda\envs\ai-app\python.exe" "C:/Users/18462/Desktop/春招实习/ai-interview/projects/rag_demo/embed_store.py"
& "E:\anaconda\envs\ai-app\python.exe" "C:/Users/18462/Desktop/春招实习/ai-interview/projects/rag_demo/generator.py"
```

跑 Step 5 前需先启动本地 Strata 服务（8080）；换数据集或换嵌入模型必须删除 `data/milvus.db` 重建库。

## 工程踩坑速查

| 坑 | 解法 |
|---|---|
| hf-xet 下载慢 | 顶部设 `HF_ENDPOINT=https://hf-mirror.com` + `HF_HUB_DISABLE_XET=1`（必须在 import 前） |
| Windows 缺 milvus-lite | `pip install pymilvus milvus-lite` 显式装两个包 |
| `not loaded` 不能 search | `insert` 后补 `load_collection()` |
| 多题评测 gRPC `Too many pings` | `MilvusClient` / `SentenceTransformer` / `CrossEncoder` 统一模块级单例懒加载 |
| `client.search()[0]` 看不懂 | 批量查询接口，外层按问题分组，长度 = `data` 向量条数；`[0]` 取第 0 个问题的命中列表 |
| PowerShell `conda activate` 无效 | 统一用解释器绝对路径 `& "E:\anaconda\envs\ai-app\python.exe"` |

详细自测与纠错记录见 `../../notes/踩坑记录.md`；Step 1–5 手写重写与逐关对拍见 `rewrite/`。
