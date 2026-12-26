# -*- coding: utf-8 -*-
"""
Step 1：文档加载 + 切分（Chunking）
把 data/raw/ 下的 txt 读进来，切成 150 字一段、相邻两段重叠 30 字的 chunk，
最后统一存成 data/chunks.json，供下一步向量化（Embedding）使用。

对应 RAG 四大支柱的第一根：Chunking。
用到的语法都是这两天刚学的：with open、列表生成式、切片、range 步长、json.dump、try/except。
"""

import json                 # Python 自带的 JSON 库：用来把 chunk 列表存成 .json 文件
from pathlib import Path    # 专门处理文件路径的标准库，比拼字符串安全、跨平台

# __file__ 是 Python 运行本文件时自动给的变量，值 = 这个 chunker.py 自己的路径
# .resolve() 把路径转成完整绝对路径（避免相对路径在不同目录下运行出错）
# .parent 向上取一层，得到文件所在的文件夹 = rag_demo 项目根目录
# 这样「不写死路径」的好处：整个 rag_demo 文件夹拷到 F 盘或服务器上，代码一行都不用改
BASE_DIR = Path(__file__).resolve().parent

# / 是 Path 的路径拼接符，等价于 "BASE_DIR 下面的 data 下面的 raw"
# RAW_DIR 指向真实存在的目录：里面躺着 5 篇我们编的脱敏测试 txt
RAW_DIR = BASE_DIR / "data" / "raw"

# OUT_PATH 是待会儿要生成的文件，现在还不存在
# 用 .json 是因为它通用、跨语言、人能打开看，而且下一步直接 json.load 就能读回来
OUT_PATH = BASE_DIR / "data" / "chunks.json"

# 切分参数，对应老师课上讲的 150 字窗口 + 30 字重叠
CHUNK_SIZE = 150    # 每块最多 150 个字符：太短丢上下文，太长检索时噪声大
OVERLAP = 30        # 相邻两块重叠 30 个字符：防止一句话正好被切在中间、两边都读不通


def split_text(text, size=CHUNK_SIZE, overlap=OVERLAP):
    """
    把一整篇文字切成多块（滑动窗口法）。
    text：清洗后的整篇文字
    size：每块最多多少字符（150）
    overlap：相邻两块重复多少字符（30）
    返回：字符串列表，每个元素是一个 chunk
    """
    # 每次前进的距离：150 - 30 = 120
    # 若写成 step = size，就是无重叠硬切，容易把句子劈断
    step = size - overlap

    chunks = []   # 空列表，用来逐个收集切好的块

    # range(0, len(text), step) 的第三个参数是步长：
    # 起点依次为 0、120、240、360……直到超出文本长度就停
    for start in range(0, len(text), step):
        # Python 切片 [起点:终点] 不含终点，所以这里正好取 size 个字符
        # 最后一块不够 150 字时，会自动只取到末尾，不会报错
        piece = text[start:start + size]

        # strip() 去掉首尾空白；如果整块都是空白就跳过，不收进结果
        if piece.strip():
            chunks.append(piece)   # 把这一块加进列表

    # 修掉「碎尾巴」：文本长度不是 120 的整数倍时，最后一块可能只剩 1~29 字
    # 它比 overlap（30）还短，说明整个都落在上一块的覆盖范围内（上一块取到 start+150，
    # 而最后一块从 start+120 开始，最多 30 字），所以直接丢掉不会丢任何内容
    # 若最后一块 >= 30 字，说明有新内容，正常保留即可
    if len(chunks) >= 2 and len(chunks[-1]) < overlap:
        chunks.pop()   # 弹出这个完全重复的碎尾巴

    return chunks


def clean_text(raw_text):
    """清洗：去掉空行和每行首尾空白，把多行拼成一整串文字。"""
    # splitlines() 按换行符把整篇文本拆成「行的列表」
    # [ ... for line in ... if line.strip() ] 是列表生成式：
    #   line.strip() 去掉这一行首尾的空格/换行；if 条件把空行滤掉
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]

    # "\n".join(lines) 把行列表重新拼成一个大字符串，行之间用一个换行隔开
    # 注意：空行已经没了，但段落换行还在，方便人工检查 chunk
    return "\n".join(lines)


def load_and_chunk():
    """遍历 raw 目录下所有 txt，逐个清洗、切块，返回带出处信息的 chunk 列表。"""
    all_chunks = []   # 总容器：所有文档切出来的块都往这里放

    # RAW_DIR.glob("*.txt") 找出目录下所有 .txt 文件
    # sorted() 排序，保证按 01、02、03 的顺序处理，结果稳定可复现
    for path in sorted(RAW_DIR.glob("*.txt")):
        # with open 会自动关文件，即使中途报错也不会泄漏
        # encoding='utf-8' 必须带，否则 Windows 默认编码读中文容易乱码
        with open(path, "r", encoding="utf-8") as f:
            text = clean_text(f.read())   # f.read() 读全文，再洗掉空行

        pieces = split_text(text)         # 调用前面写好的切分函数，得到字符串列表

        # enumerate(pieces) 同时给出「第几块」和「这一块的内容」
        for idx, piece in enumerate(pieces):
            # 每块存成一个 dict：向量化时只用 text，其它字段是元数据
            # source + index 留着做引用溯源，回答时才能说「见某文档第几块」
            all_chunks.append({
                "chunk_id": f"{path.name}#{idx}",   # 唯一编号，如 01_使用说明.txt#0
                "source": path.name,                # 来自哪个文件
                "index": idx,                       # 这个文件的第几块
                "text": piece,                      # 正文（下一步嵌入的就是它）
                "chars": len(piece),                # 字符数，方便检查有没有碎尾巴
            })

        print(f"{path.name}: {len(text)} 字 -> {len(pieces)} 块")

    return all_chunks   # 把收集好的全部 chunk 交出去


def main():
    """主流程：切分 -> 存盘 -> 打印统计和预览。"""
    try:
        chunks = load_and_chunk()

        # ensure_ascii=False 让中文原样写进文件（否则会变成 \u661f 这种转义）
        # indent=2 缩进两格，方便直接打开 chunks.json 肉眼检查
        with open(OUT_PATH, "w", encoding="utf-8") as f:
            json.dump(chunks, f, ensure_ascii=False, indent=2)

        print(f"\n共生成 {len(chunks)} 个 chunk，已保存到 {OUT_PATH}")
        print("最短一块:", min(c["chars"] for c in chunks), "字")

        # 预览前两块，肉眼确认切分和重叠都对
        for c in chunks[:2]:
            print(f"\n--- {c['chunk_id']} ({c['chars']} 字) ---")
            print(c["text"])
    except Exception as e:
        # 用刚学的 try/except 兜底：出错时打印原因，而不是一堆红字
        print("切分失败:", e)


if __name__ == "__main__":
    # 直接运行本文件时才执行 main()；被别的模块 import 时不会自动跑
    main()
