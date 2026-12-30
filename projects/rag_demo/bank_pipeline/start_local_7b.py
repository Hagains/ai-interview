# -*- coding: utf-8 -*-
"""本地 7B/8B Instruct Q4 服务启动辅助（纯本地，不调用任何在线模型）。

前置条件：
    1. 先退出 Strata（已停，显存释放到 22/6141 MiB）
    2. 运行 download_7b.py 下载 GGUF（约 4.7GB）与 llama.cpp b13810 CUDA 13.5 预编译包

服务参数（与 model_config.json 对齐）：
    - 端口 8081，上下文 4096，--n-gpu-layers 99（全放 GPU）
    - --temp 0、--n-predict 512（单次输出不超过 max_tokens 500）
    - Qwen2.5-7B-Instruct 原生无 thinking 模式，编译请求仍带 enable_thinking:false
    - 编译脚本用 --backend llamacpp 切换
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

BASE_DIR = Path(__file__).resolve().parent
CFG = json.loads((BASE_DIR / "model_config.json").read_text(encoding="utf-8"))
GGUF_PATH = BASE_DIR / "models" / CFG["gguf_file"]
LLAMA_DIR = BASE_DIR / "llama_cpp"
# CUDA 13.3 构建缺 nvcudart_hybrid64.dll，优先用同版本 Vulkan 后端（RTX 4050 全放 GPU）
EXE_CANDIDATES = [BASE_DIR / "llama_cpp_vk" / "llama-server.exe",
                  LLAMA_DIR / "llama-server.exe",
                  LLAMA_DIR / "build" / "bin" / "Release" / "llama-server.exe"]


def find_exe():
    for p in EXE_CANDIDATES:
        if p.exists():
            return str(p)
    return shutil.which("llama-server")


def main():
    if not GGUF_PATH.exists() or GGUF_PATH.stat().st_size < 4 * 1024**3:
        print(f"GGUF 缺失或未下载完整：{GGUF_PATH}")
        return 1
    exe = find_exe()
    if not exe:
        print("未找到 llama-server.exe，请先运行 download_7b.py")
        return 1

    port = urlparse(CFG["base_url"]).port
    # llama.cpp 是 C++ 程序，Windows 下中文路径 argv 会乱码；优先用纯 ASCII 的 junction 路径
    ascii_link = Path("C:/llama_models") / CFG["gguf_file"]
    model_path = str(ascii_link) if ascii_link.exists() else str(GGUF_PATH)
    cmd = [
        exe,
        "-m", model_path,
        "--host", "127.0.0.1", "--port", str(port),
        "-c", str(CFG["context"]),
        "-np", "1",
        "--n-gpu-layers", "99",
        "--temp", str(CFG["temperature"]),
        "--n-predict", "512",
    ]
    print("启动命令：", " ".join(f'"{x}"' if " " in x else x for x in cmd), flush=True)
    subprocess.run(cmd, check=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
