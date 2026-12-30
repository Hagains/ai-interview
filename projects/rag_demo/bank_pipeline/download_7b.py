# -*- coding: utf-8 -*-
"""下载本地 7B Q4 GGUF 与 llama.cpp Windows CUDA 预编译包（纯本地部署，不走在线模型 API）。

下载源：
    - GGUF: hf-mirror.com/bartowski/Qwen2.5-7B-Instruct-GGUF/Qwen2.5-7B-Instruct-Q4_K_M.gguf
    - llama.cpp: GitHub release b13810 (win-cuda-13.5-x64)
支持断点续传（HTTP Range），大文件分块落盘，打印进度。
"""

import os
import time
from pathlib import Path

import requests

BASE = Path(__file__).resolve().parent
MODELS = BASE / "models"
LLAMA = BASE / "llama_cpp"
MODELS.mkdir(parents=True, exist_ok=True)
LLAMA.mkdir(parents=True, exist_ok=True)

PROXY = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
SESSION = requests.Session()
SESSION.verify = False
if PROXY:
    SESSION.proxies = {"http": PROXY, "https": PROXY}

TARGETS = [
    ("https://hf-mirror.com/bartowski/Qwen2.5-7B-Instruct-GGUF/resolve/main/Qwen2.5-7B-Instruct-Q4_K_M.gguf",
     MODELS / "Qwen2.5-7B-Instruct-Q4_K_M.gguf"),
    # GitHub Release 资产经本地代理 502，改用 HF 镜像上的官方 b9637 Windows CUDA 13.3 预编译包
    ("https://hf-mirror.com/limnmn/llama.cpp-b9637-Windows-Runtime/resolve/main/llama-b9637-bin-win-cuda-13.3-x64.zip",
     LLAMA / "llama-b9637-bin-win-cuda-13.3-x64.zip"),
]

CHUNK = 4 * 1024 * 1024


def download(url, dest):
    if dest.exists() and dest.stat().st_size > 1024:
        # 先用 HEAD 拿总大小，若已完整则跳过
        try:
            h = SESSION.head(url, allow_redirects=True, timeout=30)
            total = int(h.headers.get("Content-Length", 0))
            if total and dest.stat().st_size == total:
                print(f"[SKIP] {dest.name} 已完整 ({total/1024**3:.2f} GB)", flush=True)
                return
        except Exception:
            pass

    done = dest.stat().st_size if dest.exists() else 0
    headers = {"Range": f"bytes={done}-"} if done else {}
    print(f"[GET] {dest.name} 从 {done/1024**3:.2f} GB 开始", flush=True)
    for attempt in range(5):
        try:
            with SESSION.get(url, headers=headers, stream=True, timeout=(30, 120)) as r:
                if r.status_code == 416:
                    print(f"[OK] {dest.name} 已完成", flush=True)
                    return
                r.raise_for_status()
                cr = r.headers.get("Content-Range", "")
                total = int(cr.split("/")[-1]) if "/" in cr else int(r.headers.get("Content-Length", 0)) + done
                mode = "ab" if r.status_code == 206 else "wb"
                if mode == "wb":
                    done = 0
                t0 = time.time()
                last = done
                with open(dest, mode) as f:
                    for buf in r.iter_content(CHUNK):
                        if buf:
                            f.write(buf)
                            done += len(buf)
                            if done - last > 200 * 1024 * 1024:
                                spd = (done - last) / max(0.1, time.time() - t0) / 1024**2
                                pct = done / total * 100 if total else 0
                                print(f"  {dest.name}: {done/1024**3:.2f}/{total/1024**3:.2f} GB ({pct:.1f}%) {spd:.1f} MB/s", flush=True)
                                t0, last = time.time(), done
                print(f"[OK] {dest.name} {done/1024**3:.2f} GB", flush=True)
                return
        except Exception as e:
            print(f"[RETRY {attempt+1}] {dest.name}: {type(e).__name__}: {e}", flush=True)
            done = dest.stat().st_size if dest.exists() else 0
            headers = {"Range": f"bytes={done}-"} if done else {}
            time.sleep(2)
    raise RuntimeError(f"下载失败：{dest.name}")


for url, dest in TARGETS:
    download(url, dest)
print("ALL_DOWNLOADS_DONE", flush=True)
