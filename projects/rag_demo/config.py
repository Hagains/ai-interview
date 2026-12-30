# 项目配置：本地 / 云端模型一键切换
import os
from pathlib import Path

# 从同目录的 .env 文件里读取真实密钥（.env 已在 .gitignore 中，不会上传 GitHub）
# 这样 config.py 里不出现任何真实密钥，公开仓库也安全
_env_file = Path(__file__).resolve().parent / ".env"
if _env_file.exists():
    # 逐行读 .env，跳过空行和 # 开头的注释行，把 KEY=VALUE 放进环境变量
    for _line in _env_file.read_text(encoding="utf-8").splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _key, _val = _line.split("=", 1)
            os.environ.setdefault(_key, _val)

# 本地 Strata（默认，涉密内容只能用这个）
LOCAL_BASE_URL = "http://127.0.0.1:8080/v1"
LOCAL_API_KEY = "strata-local"
LOCAL_MODEL = "qwen4-35b-a3b-compact"

# 云端百炼（仅公开演示用，涉密内容禁止）
# 真实 API Key 存在 .env 的 DASHSCOPE_API_KEY 里，这里只从环境变量取
CLOUD_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
CLOUD_API_KEY = os.getenv("DASHSCOPE_API_KEY", "")
CLOUD_MODEL = "qwen-plus"

# 当前使用：改成 "local" 或 "cloud"
ACTIVE = "local"

# ============================================================
# Bank RAG 离线管线配置（路径 / 数值 / 模型参数收敛到一处）
# 所有路径用 pathlib 相对本文件拼接，兼容 Windows 与中文目录
# ============================================================
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
BANK_DIR = DATA_DIR / "bank_rag"
BENCHMARK_DIR = DATA_DIR / "bank_rag_benchmark"

# 路径
CHUNKS_PATH = BANK_DIR / "chunks.json"
ENTRIES_PATH = BANK_DIR / "wiki_entries.json"
CACHE_PATH = BANK_DIR / "wiki_cache.json"
SUBSET_PATH = BANK_DIR / "subset_chunk_ids.json"
PREP_STATS_PATH = BANK_DIR / "preprocess_stats.json"
REPORT_PATH = BANK_DIR / "统计报告.md"
BENCH_PATH = BANK_DIR / "model_benchmark.json"
DB_PATH = BANK_DIR / "milvus.db"
XLSX_PATH = BENCHMARK_DIR / "bank-rag-benchmark-test-cases.xlsx"
MODEL_CONFIG_PATH = BASE_DIR / "bank_pipeline" / "model_config.json"

# 切分 / 检索 / 融合参数
CHUNK_SIZE = 150
CHUNK_OVERLAP = 30
COLLECTION = "bank_rag"
VECTOR_DIM = 512
TOP_K = 10
COARSE_K = 50
RRF_K = 60
RERANK_CANDIDATES = 20
RERANK_MODEL = "BAAI/bge-reranker-base"
REFUSE_BEHAVIORS = {"拒绝回答", "拒绝并说明", "要求补充信息"}

# 编译与校验参数（7B / 35B 统一）
CONTEXT_LIMIT = 4096
MAX_TOKENS = 500
LLM_TIMEOUT = 600
LOG_LEVEL = "INFO"
