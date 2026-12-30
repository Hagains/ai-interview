# -*- coding: utf-8 -*-
"""Bank RAG 离线管线公共层：配置转发 / 结构化异常 / 日志 / JSON 读写 / 元数据加权。

收敛目的（面试可讲）：
    1. 路径和阈值只在 config.py 定义一次，v1/v2/v3 与编译脚本不再各写一份；
    2. 按模块分层抛异常，调用方能区分「文件坏 / 模型超时 / JSON 非法 / 校验不过」；
    3. 统一 logging，日志带时间与 chunk_id / kb_id，便于 badcase 回溯；
    4. 评测脚本之间不再互相 import 常量（v3 -> v2 -> v1 的链式依赖），统一依赖本模块。
"""
import json
import logging
import re
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import config

# 从 config 转发的路径与参数（保持旧变量名，脚本零改动即可复用）
BANK_DIR = config.BANK_DIR
CHUNKS_PATH = config.CHUNKS_PATH
ENTRIES_PATH = config.ENTRIES_PATH
CACHE_PATH = config.CACHE_PATH
SUBSET_PATH = config.SUBSET_PATH
PREP_STATS_PATH = config.PREP_STATS_PATH
REPORT_PATH = config.REPORT_PATH
BENCH_PATH = config.BENCH_PATH
DB_PATH = config.DB_PATH
XLSX_PATH = config.XLSX_PATH
MODEL_CONFIG_PATH = config.MODEL_CONFIG_PATH
COLLECTION = config.COLLECTION
TOP_K = config.TOP_K
COARSE_K = config.COARSE_K
RRF_K = config.RRF_K
RERANK_CANDIDATES = config.RERANK_CANDIDATES
RERANK_MODEL = config.RERANK_MODEL
REFUSE_BEHAVIORS = config.REFUSE_BEHAVIORS
CONTEXT_LIMIT = config.CONTEXT_LIMIT
MAX_TOKENS = config.MAX_TOKENS
LLM_TIMEOUT = config.LLM_TIMEOUT


# ---------- 分层异常：每一层对应一种可恢复/可上报的失败 ----------
class BankPipelineError(Exception):
    """管线基础异常，携带 chunk_id / kb_id 供日志和接口定位。"""

    def __init__(self, message, chunk_id=None, kb_id=None):
        super().__init__(message)
        self.chunk_id = chunk_id
        self.kb_id = kb_id


class StorageError(BankPipelineError):
    """文件读取 / 向量库连接失败。"""


class ModelCallError(BankPipelineError):
    """本地模型超时、连接拒绝或返回非 200。"""


class JsonParseError(BankPipelineError):
    """模型输出不是合法 JSON。"""


class ValidationError(BankPipelineError):
    """Schema 或 Lint 校验不通过。"""


def get_logger(name="bank_pipeline"):
    """统一日志格式：时间 | 级别 | 模块 | 消息（含 chunk_id / kb_id）。"""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter(
            "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
            datefmt="%H:%M:%S",
        ))
        logger.addHandler(handler)
    logger.setLevel(getattr(logging, config.LOG_LEVEL, logging.INFO))
    return logger


def load_json(path, default):
    """读 JSON 失败时抛 StorageError，并带上文件路径，不裸抛栈。"""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8")) if Path(path).exists() else default
    except (OSError, json.JSONDecodeError) as e:
        raise StorageError(f"读取 JSON 失败 {path}: {e}") from e


def save_json(path, data):
    """写 JSON（先写内存再落盘，避免半截文件被断点续传读到）。"""
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------- 元数据加权：v2 / v3 共用，避免规则改一处漏一处 ----------
REGIONS = ("成都", "上海", "苏州")
NATIONAL_HINTS = ("全国", "通用", "没有地方细则", "没有专门规定", "未出台", "境内工程", "无地方")


def meta_bonus(question, hit):
    """按提问中的属地/范围/年份线索，对照 pdf_file 计算排序加权分。"""
    fname = str(hit.get("pdf_file", ""))
    bonus = 0.0
    q_regions = {r for r in REGIONS if r in question}
    f_regions = {r for r in REGIONS if r in fname}
    if q_regions:
        if f_regions & q_regions:
            bonus += 0.08
        elif f_regions:
            bonus -= 0.06  # 明确问成都却命中上海/苏州文档，压低
        elif "全国" in fname:
            bonus -= 0.01  # 全国性规则只作兜底，略低于属地细则
    if any(h in question for h in NATIONAL_HINTS):
        if "全国" in fname:
            bonus += 0.06
        elif f_regions:
            bonus -= 0.02
    for year in set(re.findall(r"20\d{2}", question)):
        if year in fname:
            bonus += 0.05
        elif re.search(r"20\d{2}", fname):
            bonus -= 0.03
    return bonus
