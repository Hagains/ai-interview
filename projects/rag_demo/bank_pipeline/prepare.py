# -*- coding: utf-8 -*-
"""Bank RAG Benchmark 数据预处理（第 1、2 步）。

按执行顺序：
    1. 读 data/bank_rag_benchmark/documents/*.pdf（100 份公开评测集）
    2. 逐页 pypdf 抽文本 -> 去页眉页脚 / 控制字符 / 乱码 / 多余空行 -> 存纯文本 .txt
    3. 复用 chunker.py 的 clean_text + split_text（150 字 / 重叠 30 字）按页切块
    4. 给每块生成唯一 chunk_id，附来源文件、文档编号、页码等元数据
    5. 输出 data/bank_rag/text/*.txt、data/bank_rag/chunks.json、preprocess_stats.json

为什么按页切而不是全文拼起来切：
    用户要求每块带「页码」元数据。全文拼接后一块可能横跨两页，页码就说不清；
    按页切则每块的 page 字段 100% 准确，代价是每页末尾不足 30 字的碎尾巴会被
    chunker.split_text 按原规则丢弃（该段已被上一块的重叠区覆盖）。

运行：
    E:/anaconda/envs/ai-app/python.exe bank_pipeline/prepare.py
"""

import json
import re
import sys
from pathlib import Path

from pypdf import PdfReader

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
import chunker  # 复用项目原有切分逻辑：150 字窗口 / 30 字重叠

PDF_DIR = BASE_DIR / "data" / "bank_rag_benchmark" / "documents"
OUT_DIR = BASE_DIR / "data" / "bank_rag"
TXT_DIR = OUT_DIR / "text"
CHUNKS_PATH = OUT_DIR / "chunks.json"
STATS_PATH = OUT_DIR / "preprocess_stats.json"

# 这批 PDF 的页眉页脚格式固定，按正则精确剔除，避免误删正文里的数字或条款
HEADER_FOOTER = [
    re.compile(r"安澜银行\s*·\s*对公账户运营制度\s*A\d+"),
    re.compile(r"内部操作资料\s*·\s*严禁以草稿或失效版本办理业务"),
    re.compile(r"第\s*\d+\s*页\s*(?:共\s*\d+\s*页)?"),
    re.compile(r"—+\s*本页以下无正文\s*—+"),
    re.compile(r"^[-–—]?\s*\d+\s*[-–—]?$"),  # 单独一行的纯页码
]

# 控制字符、Unicode 替换符（乱码典型标志）
GARBAGE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffd]")


def clean_page(raw_text):
    """清洗单页文本：去乱码、去页眉页脚、去多余空行，返回清洗后的行列表与剔除行数。"""
    text = GARBAGE.sub("", raw_text)
    lines = []
    removed = 0
    for line in text.splitlines():
        s = line.strip()
        if not s:
            continue
        if any(p.search(s) for p in HEADER_FOOTER):
            removed += 1
            continue
        lines.append(s)
    return lines, removed


def main():
    TXT_DIR.mkdir(parents=True, exist_ok=True)
    all_chunks = []
    stats = {
        "pdf_files": 0,
        "pages": 0,
        "removed_header_footer_lines": 0,
        "cleaned_chars": 0,
        "chunk_count": 0,
        "per_doc": [],
    }

    for pdf_path in sorted(PDF_DIR.glob("*.pdf")):
        reader = PdfReader(str(pdf_path))
        stem = pdf_path.stem
        doc_id = stem.split("_", 1)[0]
        txt_path = TXT_DIR / f"{stem}.txt"

        page_texts = []
        doc_removed = 0
        for page_no, page in enumerate(reader.pages, start=1):
            lines, removed = clean_page(page.extract_text() or "")
            doc_removed += removed
            # 逐页调用 chunker.clean_text，保证与项目原有清洗口径一致（去空行、逐行 strip）
            page_texts.append((page_no, chunker.clean_text("\n".join(lines))))

        # 整篇纯文本落盘：页与页之间用空行分隔，方便肉眼核查
        full_text = "\n\n".join(t for _, t in page_texts)
        txt_path.write_text(full_text + "\n", encoding="utf-8")

        doc_chunks = 0
        for page_no, page_text in page_texts:
            if not page_text:
                continue
            pieces = chunker.split_text(page_text)  # 150 字 / 重叠 30 字
            for page_index, piece in enumerate(pieces):
                all_chunks.append({
                    "chunk_id": f"{stem}#p{page_no}#{page_index}",  # 全局唯一，含页码
                    "doc_id": doc_id,                    # A01 ~ A100，便于按文档编号追溯
                    "source": f"{stem}.txt",             # 清洗后的纯文本文件名
                    "pdf_file": pdf_path.name,           # 原始 PDF 文件名
                    "page": page_no,                     # 页码，从 1 开始
                    "page_index": page_index,            # 本页内的第几块
                    "index": len(all_chunks),            # 全库顺序号
                    "text": piece,
                    "chars": len(piece),
                })
            doc_chunks += len(pieces)

        stats["pdf_files"] += 1
        stats["pages"] += len(reader.pages)
        stats["removed_header_footer_lines"] += doc_removed
        stats["cleaned_chars"] += len(full_text)
        stats["per_doc"].append({
            "doc_id": doc_id, "source": f"{stem}.txt",
            "pages": len(reader.pages), "chars": len(full_text), "chunks": doc_chunks,
        })
        if stats["pdf_files"] % 20 == 0:
            print(f"已处理 {stats['pdf_files']}/100 份 PDF，累计 {len(all_chunks)} 块")

    CHUNKS_PATH.write_text(json.dumps(all_chunks, ensure_ascii=False, indent=2), encoding="utf-8")

    chars_list = [c["chars"] for c in all_chunks]
    stats["chunk_count"] = len(all_chunks)
    stats["min_chunk_chars"] = min(chars_list)
    stats["max_chunk_chars"] = max(chars_list)
    stats["avg_chunk_chars"] = round(sum(chars_list) / len(chars_list), 1)
    stats["chunk_size"] = chunker.CHUNK_SIZE
    stats["overlap"] = chunker.OVERLAP
    STATS_PATH.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n完成：{stats['pdf_files']} 份 PDF / {stats['pages']} 页 -> {len(all_chunks)} 个 chunk")
    print(f"剔除页眉页脚 {stats['removed_header_footer_lines']} 行，清洗后 {stats['cleaned_chars']} 字")
    print(f"块长 min/avg/max = {stats['min_chunk_chars']}/{stats['avg_chunk_chars']}/{stats['max_chunk_chars']}")
    print(f"纯文本目录：{TXT_DIR}")
    print(f"切分结果：{CHUNKS_PATH}")


if __name__ == "__main__":
    main()
