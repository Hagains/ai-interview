# -*- coding: utf-8 -*-
"""FastAPI 服务入口：把离线评测链路搬成可调用的 HTTP 接口。

启动命令（在 rag_demo 目录执行）：
    E:/anaconda/envs/ai-app/python.exe -m uvicorn api.main:app --port 8000
接口文档：http://127.0.0.1:8000/docs

执行顺序（一次 /query 背后到底发生了什么）：
    ① 启动时 lifespan 预加载：Milvus Lite 连接 + bge 嵌入模型 + bge-reranker-base
       + 35B 客户端 + chunks.json / wiki_entries.json 反查表（单例，不每请求重载）
    ② retrieve_v3：查询拆分 → 每路粗筛 Top30 + 元数据加权 → RRF(k=60) → 精排 Top10
    ③ build_context：原文块为唯一事实依据，按 chunk_id 挂 Wiki 导航摘要（仅定位）
    ④ 本地 35B 生成，要求结论标【Axx 第N页】
    ⑤ 页码硬校验：答案引用的 (doc, page) 必须来自命中块，非法引用单独返回

设计取舍：/query 用普通 def 而不是 async def。检索和 requests 调模型都是阻塞操作，
写成 async 会卡住事件循环；普通 def 由 FastAPI 放进线程池，多个请求才能并发。
"""

import os

# 必须在导入 sentence_transformers / huggingface_hub 之前设置，避免 HF 官方直连 502
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")

import time
from contextlib import asynccontextmanager

import requests
from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pymilvus import MilvusClient
from sentence_transformers import CrossEncoder

import config
from api.schemas import (
    HealthResponse, IngestRequest, IngestResponse, LintRequest, LintResponse,
    QueryRequest, QueryResponse,
)
from bank_pipeline.common import (
    BANK_DIR, CHUNKS_PATH, COLLECTION, DB_PATH, ENTRIES_PATH, RERANK_MODEL,
    get_logger, load_json,
)
from bank_pipeline.evaluate_bank_answer import (
    REFUSE_TEXT, build_context, parse_citations,
)
# V4：9 个 badcase 复测修好 8 个（3 提示词修复 + 5 评测口径修正），线上 /query 直接吃验证过的版本
from bank_pipeline.evaluate_bank_v4 import SYSTEM_PROMPT_V4
from bank_pipeline.evaluate_bank_v3 import retrieve_v3
from embed_store import get_embed_model
from llm_client import LLMClient

log = get_logger("api")


def build_runtime():
    """启动时一次性加载所有重资源，之后所有请求共用这一份。"""
    log.info("加载向量库与模型（首次启动约十几秒）...")
    client = MilvusClient(uri=str(DB_PATH))
    client.load_collection(collection_name=COLLECTION)  # Milvus 特有：必须先 load 才能 search
    embed = get_embed_model()
    reranker = CrossEncoder(RERANK_MODEL)
    llm = LLMClient()

    chunks = load_json(CHUNKS_PATH, [])
    entries = load_json(ENTRIES_PATH, [])
    runtime = {
        "client": client,
        "embed": embed,
        "reranker": reranker,
        "llm": llm,
        "chunk_count": len(chunks),
        "wiki_by_chunk": {e["wiki_id"]: e for e in entries},
    }
    log.info("就绪 | 原文块=%d | Wiki 条目=%d | 模型=%s",
             len(chunks), len(entries), llm.model)
    return runtime


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.rag = build_runtime()
    yield
    log.info("服务关闭")


app = FastAPI(title="Bank RAG 本地问答服务", lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """统一 422 结构，Java 侧不必兼容 FastAPI 默认的多变格式。"""
    return JSONResponse(
        status_code=422,
        content={"error": "validation_error", "detail": jsonable_encoder(exc.errors())},
    )


@app.get("/", include_in_schema=False)
def root():
    return {"message": "Bank RAG 本地问答服务，接口文档见 /docs"}


@app.get("/health", response_model=HealthResponse)
def health():
    rt = app.state.rag
    try:
        resp = requests.get(f"{config.LOCAL_BASE_URL}/models", timeout=3)
        reachable = resp.status_code == 200
    except Exception:
        reachable = False
    return HealthResponse(
        status="ok" if rt and reachable else "degraded",
        collection=COLLECTION,
        chunks=rt["chunk_count"] if rt else 0,
        wiki_entries=len(rt["wiki_by_chunk"]) if rt else 0,
        model=rt["llm"].model if rt else "",
        local_llm_reachable=reachable,
    )


@app.post("/query", response_model=QueryResponse)
def query(req: QueryRequest):
    """真实问答链路：V3 检索 + Wiki 导航 + 35B 生成 + 页码硬校验。"""
    rt = app.state.rag
    if rt is None:
        raise HTTPException(status_code=503, detail="检索资源尚未加载完成")

    t0 = time.time()
    # ① 检索：不动向量库，完全复用评测脚本里验证过的 V3 逻辑
    hits, subqs = retrieve_v3(req.question, rt["client"], rt["embed"],
                              rt["reranker"], top_k=req.top_k)
    context, wiki_hits = build_context(hits, rt["wiki_by_chunk"])
    legal_pages = {(h["doc_id"], int(h["page"])) for h in hits}

    # ② 生成：只调本地 127.0.0.1 的 35B，不出网
    try:
        answer = rt["llm"].ask(req.question, context=context, system_prompt=SYSTEM_PROMPT_V4)
    except Exception as e:
        log.error("模型调用失败: %s", e)
        raise HTTPException(status_code=503, detail=f"本地模型调用失败: {type(e).__name__}: {e}")

    # ③ 页码硬校验：零幻觉页码的关键一步，非法引用单独列出来给调用方
    cites = parse_citations(answer)
    bad = [c for c in cites if c not in legal_pages]
    refused = REFUSE_TEXT in answer
    # 整题拒答时不挂来源：检索到相似块 ≠ 这些块支撑了答案
    sources = [] if answer.strip() == "资料中未找到相关内容，无法回答。" else [
        f"{h['doc_id']} 第{h['page']}页 | {h['pdf_file']}" for h in hits
    ]

    return QueryResponse(
        answer=answer,
        citations=[f"{d} 第{p}页" for d, p in cites],
        bad_citations=[f"{d} 第{p}页" for d, p in bad],
        sources=sources,
        retrieved_docs=list(dict.fromkeys(h["doc_id"] for h in hits)),
        wiki_hits=wiki_hits,
        page_hard_ok=bool(cites) and not bad,
        refused=refused,
        model=rt["llm"].model,
        seconds=round(time.time() - t0, 1),
        kb_ids=req.kb_ids or [],  # 预留权限字段，跨库路由未实现，暂不改变检索范围
    )


@app.post("/ingest", response_model=IngestResponse)
def ingest(req: IngestRequest):
    """数据契约已定义；入库目前由离线管线 prepare.py / compile_wiki.py 负责。"""
    raise HTTPException(status_code=501, detail="HTTP 入库待实现，当前走离线管线")


@app.post("/lint", response_model=LintResponse)
def lint(req: LintRequest):
    """数据契约已定义；巡检目前由 wiki/lint.py 离线执行。"""
    raise HTTPException(status_code=501, detail="HTTP 巡检待实现，当前走 wiki/lint.py")
