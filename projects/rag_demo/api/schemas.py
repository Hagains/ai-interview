"""Pydantic 请求/响应模型（D9 填）。

作用：约定 Java 后端与 Python 服务之间的 JSON 格式，缺失字段自动返回 422。

【TODO D9】
1. class QueryRequest(BaseModel): question: str  # 问题非空校验用 Field(...)
2. class QueryResponse(BaseModel): answer: str; sources: list[str]; kb_ids: list[str]
3. class IngestRequest / IngestResponse
4. class LintRequest / LintResponse
5. 自定义 422 错误返回格式，保证错误 JSON 结构统一
"""
