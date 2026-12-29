#!/usr/bin/env python3
"""仙宫云官方方法一的加速分支：24 线程 × 32MB Range 分片并发替代单条 wget。

🔴 实测（2026-12-29）：http://hf.x-gpu.com 不支持 Range（返回 200 而非 206），
https://hf-mirror.com 对未缓存大文件分片易 429 限流；分片统一走支持 206 的
https://huggingface.co（单连接实测 7.6MB/S，24 线程并发更快）。
场景：单条 wget -nc -P（方法一，走 hf.x-gpu.com）实测 <20MB/S、首下未命中平台缓存时启用；
文件同样直接落 models/ 实际目录、不自己挂软链（平台关机/开机自动建软链）。

云机 Terminal 运行：
  python cloud_model_download_fast.py "<HF_URL>" --dir /root/ComfyUI/models/diffusion_models/ \
      --as <工作流引用名> --size <精确字节数> --sha256 <期望sha256>
"""
import argparse
import concurrent.futures
import hashlib
import os
import sys
import threading
import time
import urllib.request

CHUNK = 32 * 1024 * 1024
WORKERS = 24
lock = threading.Lock()
done_bytes = 0
done_set = set()
start_time = time.time()
ARGS = None
URL = None


def log(*a):
    with lock:
        print(*a, flush=True)


def to_range_source(url):
    """统一映射到支持 HTTP 206 Range 的 huggingface.co；hf.x-gpu.com 不支持分片，hf-mirror 易 429。"""
    for prefix in ("http://huggingface.co", "http://hf.x-gpu.com",
                   "https://hf.x-gpu.com", "https://hf-mirror.com"):
        if url.startswith(prefix):
            return "https://huggingface.co" + url[len(prefix):]
    return url


def fetch_chunk(idx):
    global done_bytes
    start = idx * CHUNK
    end = min(start + CHUNK, ARGS.size) - 1
    want = end - start + 1
    for attempt in range(8):
        try:
            req = urllib.request.Request(URL, headers={
                "Range": f"bytes={start}-{end}", "User-Agent": "curl/7.81",
            })
            with urllib.request.urlopen(req, timeout=120) as r:
                if r.status != 206:
                    raise RuntimeError(f"HTTP {r.status} != 206")
                data = r.read()
            if len(data) != want:
                raise RuntimeError(f"len {len(data)} != {want}")
            if idx == 0 and b"__metadata__" not in data[:2000]:
                raise RuntimeError("首片无 __metadata__，疑似限流文本")
            fd = os.open(ARGS.target, os.O_RDWR | os.O_CREAT)
            try:
                os.pwrite(fd, data, start)
            finally:
                os.close(fd)
            with lock:
                done_set.add(idx)
                with open(ARGS.done, "a") as f:
                    f.write(f"{idx}\n")
                done_bytes += want
                if done_bytes % (1024 * 1024 * 1024) < CHUNK:
                    el = time.time() - start_time
                    log(f"累计 {done_bytes}/{ARGS.size} ({done_bytes/ARGS.size*100:.1f}%) 均速 {done_bytes/el/1048576:.1f} MiB/s")
            return
        except Exception as e:
            if attempt == 7:
                raise RuntimeError(f"分片 {idx} 失败: {e}")
            time.sleep(min(2 ** attempt, 8))


def main():
    global ARGS, URL, done_bytes
    ap = argparse.ArgumentParser()
    ap.add_argument("url", help="HuggingFace 单文件下载链接")
    ap.add_argument("--dir", required=True, help="实际模型目录")
    ap.add_argument("--as", dest="rename", help="下载后改名为工作流引用名")
    ap.add_argument("--size", type=int, required=True, help="期望精确字节数")
    ap.add_argument("--sha256", required=True, help="期望 sha256")
    ap.add_argument("--workers", type=int, default=WORKERS)
    ARGS = ap.parse_args()
    URL = to_range_source(ARGS.url)
    d = ARGS.dir.rstrip("/") + "/"
    os.makedirs(d, exist_ok=True)
    base = os.path.basename(URL.split("?")[0])
    ARGS.target = os.path.join(d, base)
    ARGS.done = ARGS.target + ".done"

    if os.path.isfile(ARGS.done):
        for line in open(ARGS.done):
            if line.strip().isdigit():
                done_set.add(int(line.strip()))
    existing = os.path.getsize(ARGS.target) if os.path.isfile(ARGS.target) else 0
    if existing > ARGS.size:
        os.remove(ARGS.target)
        if os.path.isfile(ARGS.done):
            os.remove(ARGS.done)
        existing = 0
        done_set.clear()
    if not done_set and existing >= CHUNK:
        with open(ARGS.target, "rb") as f:
            if b"__metadata__" not in f.read(2000):
                os.remove(ARGS.target)
                existing = 0
        if existing >= CHUNK:
            with open(ARGS.done, "w") as f:
                for i in range(existing // CHUNK):
                    f.write(f"{i}\n")
                    done_set.add(i)
    total_chunks = (ARGS.size + CHUNK - 1) // CHUNK
    done_bytes = sum(min(CHUNK, ARGS.size - i * CHUNK) for i in done_set)
    log(f"源 {URL.split('/')[2]} | 已有 {existing} 字节，复用 {len(done_set)}/{total_chunks} 片；待下 {total_chunks - len(done_set)} 片")

    idxs = [i for i in range(total_chunks) if i not in done_set]
    with concurrent.futures.ThreadPoolExecutor(max_workers=ARGS.workers) as ex:
        list(ex.map(fetch_chunk, idxs))

    log("分片完成，校验 sha256...")
    h = hashlib.sha256()
    with open(ARGS.target, "rb") as f:
        for b in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(b)
    sha = h.hexdigest()
    size = os.path.getsize(ARGS.target)
    if size != ARGS.size or sha.lower() != ARGS.sha256.lower():
        sys.exit(f"FAIL: size={size} sha={sha}")
    os.remove(ARGS.done)
    final = ARGS.target
    if ARGS.rename:
        final = os.path.join(d, ARGS.rename)
        if os.path.lexists(final) and os.path.abspath(final) != os.path.abspath(ARGS.target):
            os.remove(final)
        if os.path.abspath(final) != os.path.abspath(ARGS.target):
            os.replace(ARGS.target, final)
    log(f"OK: {final} size={size} sha256={sha}")


if __name__ == "__main__":
    main()
