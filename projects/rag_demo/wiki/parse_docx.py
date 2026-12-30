# -*- coding: utf-8 -*-
"""把真实 .docx 文档抽成纯文本，存进 data/raw_real/ 作为 LLM Wiki 的原料。

为什么不用 python-docx：本机 pip 无网络，而 .docx 本质就是一个 zip 包，
里面 word/document.xml 装着正文，用 Python 自带的 zipfile + xml.etree 就能读。

运行方式（在 rag_demo 目录执行）：
    E:/anaconda/envs/ai-app/python.exe -m wiki.parse_docx
"""

import os
import sys
import zipfile                      # 标准库：读写 .zip 压缩包（.docx 就是 zip）
import xml.etree.ElementTree as ET  # 标准库：解析 XML
from pathlib import Path

# 把项目根目录加进模块搜索路径，这样无论从哪个目录启动都能 import chunker / config
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

# 源文档目录用环境变量覆盖，默认指向项目内 data/raw_docs（不写死本机路径）
SOURCE_DIR = Path(os.getenv("WIKI_SOURCE_DIR", str(BASE_DIR / "data" / "raw_docs")))
RAW_REAL_DIR = BASE_DIR / "data" / "raw_real"

# 示例文件名 -> 知识库编号（kb_id）；换成自己的 .docx 后改这里即可
FILE_TO_KB = {
    "任务书.docx": "kb_task",        # 任务要求、技术指标
    "开题报告.docx": "kb_report",    # 研究方案、硬件选型
    "开题答辩讲稿.docx": "kb_report",
}

# Word XML 的命名空间：元素名前面都带这个前缀，查找时必须写完整
W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def extract_docx_text(path):
    """读一个 .docx 文件，按顺序把所有段落的文字拼成一段纯文本。"""
    # zipfile.ZipFile 打开压缩包；with 保证读完自动关闭
    with zipfile.ZipFile(path, "r") as zf:
        # document.xml 是 Word 正文所在的文件
        xml_bytes = zf.read("word/document.xml")

    # ET.fromstring 把 XML 字节流解析成一棵树
    root = ET.fromstring(xml_bytes)

    # Word 里每一个自然段是一个 <w:p> 标签
    # .iter() 会按文档顺序遍历所有该标签，不会漏掉表格里的段落
    paragraphs = []
    for p in root.iter(W_NS + "p"):
        # 一个段落里可能分成多个 <w:t> 文本片段（比如中间有加粗、超链接）
        # 把它们依次取出来拼成这一段的完整文字
        parts = [t.text or "" for t in p.iter(W_NS + "t")]
        line = "".join(parts).strip()
        if line:                       # 跳过空段落
            paragraphs.append(line)

    # 用换行把段落重新连起来，保留原来的结构
    return "\n".join(paragraphs)


def main():
    """遍历 FILE_TO_KB，逐个解析并写出 .txt。"""
    RAW_REAL_DIR.mkdir(parents=True, exist_ok=True)  # 目录不存在就创建

    for filename, kb_id in FILE_TO_KB.items():
        src = SOURCE_DIR / filename
        if not src.exists():
            print(f"跳过（文件不存在）：{src}")
            continue

        text = extract_docx_text(src)
        # 输出文件名保持原名，只把后缀改成 .txt
        out = RAW_REAL_DIR / (src.stem + ".txt")
        out.write_text(text, encoding="utf-8")
        print(f"{filename} -> {out.name} | {len(text)} 字 | kb_id={kb_id}")


if __name__ == "__main__":
    main()
