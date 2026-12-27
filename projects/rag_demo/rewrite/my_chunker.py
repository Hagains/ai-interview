# -*- coding: utf-8 -*-
"""
Step 1 精写：文档加载 + 切分（合上原版 chunker.py，自己敲）

要求：
1. 从上级目录的 data/raw/ 读所有 .txt（sorted 保证顺序稳定）
2. clean_text：去掉空行与每行首尾空白，再用 "\n" 拼回整串
3. split_text(text, size=150, overlap=30)：滑动窗口，step = size - overlap
   - 用 text[start:start + size]（冒号切片，不是逗号；上界是 size）
   - 最后一块 < overlap 且总块数 >= 2 时 pop()
4. load_and_chunk：每块打包成 dict，五个字段：
   chunk_id / source / index / text / chars
5. 存到 rewrite/my_chunks.json（不要覆盖原版 data/chunks.json）
   json.dump(..., ensure_ascii=False, indent=2)
6. 全部放 if __name__ == "__main__": 入口里跑

自测：写完后运行 check.py 第 1 关，与原版逐块对拍。
"""

import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent   # rag_demo 根目录
RAW_DIR = BASE_DIR / "data" / "raw"
OUT_PATH = Path(__file__).resolve().parent / "my_chunks.json"

CHUNK_SIZE = 150
OVERLAP = 30


def split_text(text, size=CHUNK_SIZE, overlap=OVERLAP):
    """滑动窗口切分，返回字符串列表。"""
    if not text:
        return []
    if overlap < 0 or size <= overlap:
        raise ValueError("size 必须大于 overlap,且overlap不能为负")

    step = size - overlap
    result = []
    for start in range(0, len(text), step):
        piece = text[start:start+size]
        result.append(piece)

    if len(result) > 1 and len(result[-1]) < overlap:
        result.pop()

    return result

def clean_text(raw_text):
    """清洗：去空行、去每行首尾空白，拼回一整串。"""
    if not raw_text:
        return ""

    cleaned_lines = []
    for line in raw_text.splitlines():
        while line[:1] == ' ':
            line = line[1:]
        # 【纠错】原来写 line[:-1] == ' '，那是「去掉最后一格后的整串」，
        # 判最后一个字符要和上面的 line[:1] 对称，写 line[-1:]。
        while line[-1:] == ' ':
            line = line[:-1]
        if line:
            cleaned_lines.append(line)

    return "\n".join(cleaned_lines)

def load_and_chunk():
    """遍历 raw 目录所有 txt，清洗、切块，返回带出处信息的 dict 列表。"""
    all_chunks = []

    # 【纠错】去掉 RAW_DIR 判空静默返回，路径错时直接报 FileNotFoundError 更好排查
    for path in sorted(RAW_DIR.glob("*.txt")):
        with open(path, "r", encoding="utf-8") as f:
            text = clean_text(f.read())

        pieces = split_text(text)

        # 【纠错】这段原来顶格，跑在 for path 外面，只处理了最后一篇 txt（8 块）
        for idx, piece in enumerate(pieces):
            all_chunks.append({
                "chunk_id": f"{path.name}#{idx}",
                "source": path.name,
                "index": idx,
                "text": piece,
                "chars": len(piece),
            })

        print(f"{path.name}: {len(text)}字 -> {len(pieces)}块")

    return all_chunks



def main():
    """切分 -> 存盘 -> 打印块数与最短块字数。"""
    try:
        chunks = load_and_chunk()

        with open(OUT_PATH, "w", encoding="utf-8") as f:
            json.dump(chunks, f, ensure_ascii=False, indent=2)
        
        print(f"\n共生成{len(chunks)}个chunk，已保存到{OUT_PATH}")
        # 【纠错】原来写 c["chunks"] / c["chunk"]，字段名是 chars
        print("最短一块：", min(c["chars"] for c in chunks), "字")

        for c in chunks[:2]:
            print(f"\n {c['chunk_id']} ({c['chars']}字) ---")
            print(c["text"])
    except Exception as e:
        # 【纠错】调试期别吞异常，raise 才能看到完整行号
        print("切分失败:", repr(e))
        raise

if __name__ == "__main__":
    main()
