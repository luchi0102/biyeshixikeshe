"""从魔塔社区（ModelScope）下载 BGE 向量 / 重排模型（支持断点续传与 SHA256 校验）。

推荐直接使用 modelscope CLI：
    modelscope download --model BAAI/bge-base-zh-v1.5 --local_dir models/bge-base-zh-v1.5
    modelscope download --model BAAI/bge-reranker-v2-m3 --local_dir models/bge-reranker-v2-m3

若没有 modelscope SDK / 下载中断，可使用本脚本（纯标准库 + curl，按 16MB 分块并发）：
    python backend/scripts/download_models.py --target models
    python backend/scripts/download_models.py --only embed
下载后把 .env 的 EMBEDDING_MODEL_PATH / RERANKER_MODEL_PATH 指向本地目录，例如：
    EMBEDDING_MODEL_PATH=models/bge-base-zh-v1.5
    RERANKER_MODEL_PATH=models/bge-reranker-v2-m3
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from _bootstrap import PROJECT_ROOT

API = "https://www.modelscope.cn/api/v1/models/{}/repo/files?Revision=master&Root={}"
BASE = "https://www.modelscope.cn/models/{}/resolve/master/{}"
CHUNK = 16 * 1024 * 1024
WORKERS = 5

MODELS = {
    "embed": ("BAAI/bge-base-zh-v1.5", "bge-base-zh-v1.5"),
    "rerank": ("BAAI/bge-reranker-v2-m3", "bge-reranker-v2-m3"),
}


def fetch(url: str, headers: dict | None = None, timeout: int = 60, retries: int = 8) -> bytes:
    err: Exception | None = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", **(headers or {})})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as exc:  # noqa: BLE001
            err = exc
            time.sleep(min(2**i, 15))
    raise RuntimeError(f"fetch failed: {url} :: {err}")


def list_blobs(model_id: str, root: str = "") -> list[dict]:
    data = json.loads(fetch(API.format(model_id, urllib.parse.quote(root))).decode("utf-8"))
    out: list[dict] = []
    for f in data.get("Data", {}).get("Files", []):
        if f.get("Type") == "tree":
            if f["Path"] in ("assets",):
                continue
            out += list_blobs(model_id, f["Path"])
        elif f.get("Type") == "blob":
            if f["Name"].lower().endswith((".png", ".jpg", ".jpeg", ".gif")) or f["Name"] in ("README.md", ".gitattributes"):
                continue
            out.append(f)
    return out


def download_chunk(model_id: str, rel: str, start: int, end: int, path: str, expected: int) -> None:
    if os.path.exists(path) and os.path.getsize(path) == expected:
        return
    url = BASE.format(model_id, urllib.parse.quote(rel))
    data = fetch(url, {"Range": f"bytes={start}-{end}"}, timeout=120)
    if len(data) != expected:
        raise RuntimeError(f"short range {rel} {start}-{end}: {len(data)} != {expected}")
    with open(path, "wb") as fh:
        fh.write(data)


def sha256_of(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def download_file(model_id: str, target: Path, f: dict) -> None:
    rel, size, sha = f["Path"], int(f["Size"]), f.get("Sha256", "")
    out = target / rel.replace("/", os.sep)
    if out.exists() and out.stat().st_size == size:
        if not sha or sha256_of(str(out)).lower() == sha.lower():
            print(f"[SKIP] {rel}", flush=True)
            return
    out.parent.mkdir(parents=True, exist_ok=True)
    print(f"[START] {rel} {size / 1048576:.1f} MB", flush=True)
    if size <= CHUNK * 2:
        data = fetch(BASE.format(model_id, urllib.parse.quote(rel)), timeout=180)
        if len(data) != size:
            raise RuntimeError(f"size mismatch {rel}: {len(data)} != {size}")
        out.write_bytes(data)
    else:
        n = (size + CHUNK - 1) // CHUNK
        tmp = Path(str(out) + ".chunks")
        tmp.mkdir(parents=True, exist_ok=True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as ex:
            futs = []
            for i in range(n):
                st = i * CHUNK
                en = min(size - 1, st + CHUNK - 1)
                futs.append(ex.submit(download_chunk, model_id, rel, st, en, str(tmp / f"{i:04d}.part"), en - st + 1))
            done = 0
            for fut in concurrent.futures.as_completed(futs):
                fut.result()
                done += 1
                if done % 10 == 0 or done == n:
                    print(f"  {rel} {done}/{n} chunks", flush=True)
        with open(out, "wb") as fo:
            for i in range(n):
                part = tmp / f"{i:04d}.part"
                with open(part, "rb") as fi:
                    while True:
                        block = fi.read(1 << 20)
                        if not block:
                            break
                        fo.write(block)
                part.unlink()
        try:
            tmp.rmdir()
        except OSError:
            pass
    if sha and sha256_of(str(out)).lower() != sha.lower():
        raise RuntimeError(f"sha256 mismatch: {rel}")
    print(f"[DONE] {rel} {out.stat().st_size} bytes", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="下载 BGE 本地模型（魔塔社区）")
    parser.add_argument("--only", choices=["both", "embed", "rerank"], default="both")
    parser.add_argument("--target", default=str(PROJECT_ROOT / "models"), help="模型根目录（默认项目下 models/）")
    args = parser.parse_args()
    target_root = Path(args.target)
    keys = ["embed", "rerank"] if args.only == "both" else [args.only]
    for key in keys:
        model_id, folder = MODELS[key]
        target = target_root / folder
        blobs = list_blobs(model_id)
        total = sum(int(x["Size"]) for x in blobs) / 1048576
        print(f"\n=== {model_id} → {target}（{len(blobs)} 文件，{total:.1f} MB）", flush=True)
        for f in sorted(blobs, key=lambda x: -int(x["Size"])):
            download_file(model_id, target, f)
        print(f"完成：{target}", flush=True)
    print("\n全部完成。请在 .env 中设置：")
    print("  EMBEDDING_MODEL_PATH=models/bge-base-zh-v1.5")
    print("  RERANKER_MODEL_PATH=models/bge-reranker-v2-m3")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
