# -*- coding: utf-8 -*-
"""Pydantic 请求 / 响应模型：约定 Java 后端与 Python 服务之间的 JSON 格式。

FastAPI 会拿这些类自动生成 /docs 的接口文档和请求校验：
字段缺失、类型不对、question 为空，框架直接返回 422，不用自己写 if 判断。

接口分层（真实进度，别讲混）：
  /query  已接真实链路：V3 检索 + Wiki 导航 + 本地 35B 生成 + 页码硬校验
  /health 已实现：检查向量库 / Wiki 条目 / 本地模型服务是否就绪
  /ingest /lint 仅定义数据契约，实现仍属离线管线阶段（返回 501）
"""

from typing import Any

from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    """一次问答请求。

    kb_ids 是为将来 Java 侧传入「用户可见知识库列表」预留的权限字段；
    目前跨库 store/router 尚未实现，传入也不会改变检索范围。
    """

    question: str = Field(..., min_length=1, max_length=500, description="用户问题，不能为空")
    top_k: int = Field(default=10, ge=1, le=20, description="最终送进生成的原文块数量")
    kb_ids: list[str] | None = Field(default=None, description="预留：用户可见知识库列表")


class QueryResponse(BaseModel):
    """一次问答响应：答案 + 可核验的出处。"""

    answer: str
    citations: list[str] = Field(default_factory=list, description="答案里的【Axx 第N页】引用")
    bad_citations: list[str] = Field(default_factory=list, description="不在命中块里的非法引用")
    sources: list[str] = Field(default_factory=list, description="命中块出处，用于前端展示")
    retrieved_docs: list[str] = Field(default_factory=list, description="命中文档编号")
    wiki_hits: int = 0
    page_hard_ok: bool = Field(default=False, description="引用页码是否全部来自命中块")
    refused: bool = False
    model: str = ""
    prompt_version: str = "v4"
    seconds: float = 0.0
    kb_ids: list[str] = Field(default_factory=list, description="预留：本次实际使用的库")


class HealthResponse(BaseModel):
    status: str
    collection: str
    chunks: int
    wiki_entries: int
    model: str
    local_llm_reachable: bool
    kb_routing: str = "未实现：跨库 store/router 仍为骨架"


class IngestRequest(BaseModel):
    """预留：文档入库请求（离线 compile_wiki.py 负责，HTTP 接口待实现）。"""

    doc_id: str = Field(..., min_length=1)
    text: str = Field(..., min_length=1)
    kb_id: str | None = None


class IngestResponse(BaseModel):
    doc_id: str
    chunk_count: int
    status: str


class LintRequest(BaseModel):
    """预留：Wiki 条目巡检请求。"""

    wiki_ids: list[str] | None = None


class LintResponse(BaseModel):
    checked: int
    issues: list[dict[str, Any]] = Field(default_factory=list)


class ErrorResponse(BaseModel):
    """统一 422 错误返回体，保证校验失败的 JSON 结构稳定。"""

    error: str = "validation_error"
    detail: list[dict[str, Any]] = Field(default_factory=list)
