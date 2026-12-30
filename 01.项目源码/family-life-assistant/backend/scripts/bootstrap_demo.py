"""一键准备演示环境：建表 → 入库 → 写入初始画像。

用法：
    python backend/scripts/bootstrap_demo.py             # 幂等，不清空已有数据
    python backend/scripts/bootstrap_demo.py --reset     # 清空应用表、重建并重新入库/写入画像
"""

from __future__ import annotations

import argparse
import json
import sys
import time

from _bootstrap import PROJECT_ROOT  # noqa: F401

from app.config import get_settings
from app.db import bootstrap_database, database_health
from app.persistence import Persistence
from app.rag.embeddings import LazyHuggingFaceEmbeddings
from app.rag.ingest import ingest_handbook


def main() -> int:
    parser = argparse.ArgumentParser(description="拾光家演示环境一键初始化")
    parser.add_argument("--reset", action="store_true", help="清空应用表、重新入库并写入初始画像（清空会话与记忆）")
    args = parser.parse_args()
    settings = get_settings()
    t0 = time.perf_counter()
    embeddings = LazyHuggingFaceEmbeddings(settings)
    p: Persistence | None = None
    try:
        print("[1/3] 初始化数据库与扩展 ...")
        info = bootstrap_database(settings, reset=args.reset)
        print(json.dumps(info, ensure_ascii=False))
        print("[2/3] 向量化并入库家庭手册 ...")
        ing = ingest_handbook(settings, reset=args.reset, embeddings=embeddings)
        print(ing.message)
        print("[3/3] 写入初始长期画像 ...")
        p = Persistence(settings, embeddings)
        p.initialize()
        added = p.seed_profiles()
        counts = p.profile_counts()
        print(json.dumps({"added": added, "counts": counts}, ensure_ascii=False))
    except Exception as exc:  # noqa: BLE001
        print(f"[FAIL] 初始化失败：{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    finally:
        if p is not None:
            p.close()
    health = database_health(settings)
    print("\n当前数据库状态：")
    print(json.dumps(health, ensure_ascii=False, indent=2))
    print(f"\n完成，耗时 {time.perf_counter() - t0:.1f}s。可启动后端：uvicorn app.main:app --app-dir backend --port 8000")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
