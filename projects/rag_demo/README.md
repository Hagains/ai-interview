# 本地离线 RAG 文档问答系统（rag_demo）

基于本地大模型 + Milvus Lite + Cross-encoder 精排的文档问答系统。全流程离线运行，数据不出本机，用于验证 RAG 六大环节（切分 → 嵌入建库 → 粗筛 → 精排 → 生成 → 评测）的设计与调优。

- **嵌入模型**：`BAAI/bge-small-zh-v1.5`（512 维，归一化）
- **向量库**：Milvus Lite（COSINE + FLAT，显式 schema）
- **重排模型**：`BAAI/bge-reranker-base`（Cross-encoder，输出相关性 logit）
- **生成模型**：Strata 本地服务 `qwen4-35b-a3b-compact`（35B 总参 / 3B 激活的 MoE，RTX 4050 Laptop 6GB 可跑）
- **语料**：`data/raw/` 下 5 篇脱敏虚构文档（星河智能室内环境监测仪相关），切出 38 块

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

- **Recall@10**：粗筛把答案块捞进 Top10 的比例，是整条链路的上限（漏了后面救不回）
- **Recall@3 / MRR@3**：精排后真正喂给模型的三块质量；MRR 看正确块排第几位（第 1 得 1 分、第 2 得 0.5 分）
- **安全拒答率**：应拒题中正确拒答的比例，**安全底线，比答对率更优先**
- **答案准确率 / 忠实度**：命中关键事实（如 800 ppm）且无资料外编造；出处准确率看标注的「依据第几块」是否真为来源
- **调参本质**：调 `0.43` 是在召回率与拒答率之间权衡——拉高会把措辞不同但真相关的块滤掉，拉低则噪声涌入

---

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
