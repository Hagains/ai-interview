"""FastAPI 服务入口（D8 起手写扩展）。

启动命令（在 rag_demo 目录执行）：
    E:/anaconda/envs/ai-app/python.exe -m uvicorn api.main:app --reload
接口文档：http://127.0.0.1:8000/docs
"""

from fastapi import FastAPI

app = FastAPI()

@app.get("/")
async def root():
    return{"message": "Hello World"}

# 【D9 待加】POST /query：用 Pydantic 定义 QueryRequest / QueryResponse
# 【D10 待加】/query 接入 generator，实调本地 Qwen
# 【阶段 5 待加】POST /ingest、POST /lint，供 Java 侧调用

