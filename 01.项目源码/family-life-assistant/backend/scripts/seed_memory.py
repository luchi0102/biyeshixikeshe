"""幂等写入初始长期画像（PostgresStore + langmem namespace：family_profiles/<member>）。"""

from __future__ import annotations

import argparse
import json
import sys
import time

from _bootstrap import PROJECT_ROOT  # noqa: F401

from app.config import get_settings
from app.persistence import Persistence, profile_namespace
from app.rag.embeddings import LazyHuggingFaceEmbeddings


def main() -> int:
    parser = argparse.ArgumentParser(description="写入初始家庭画像")
    parser.add_argument("--reset-profiles", action="store_true", help="先删除现有全部长期画像再写入种子（不会动会话 checkpoint）")
    args = parser.parse_args()
    settings = get_settings()
    embeddings = LazyHuggingFaceEmbeddings(settings)
    p = Persistence(settings, embeddings)
    t0 = time.perf_counter()
    try:
        p.initialize()
        if args.reset_profiles:
            for mid in ("dad", "mom", "child", "grandpa", "grandma"):
                for item in p.list_profiles(mid):
                    p.store.delete(profile_namespace(mid), item["memory_id"])
            print("已清空旧长期画像")
        added = p.seed_profiles()
        counts = p.profile_counts()
        print(json.dumps({"added": added, "counts": counts, "total": sum(counts.values())}, ensure_ascii=False, indent=2))
        print(f"耗时 {time.perf_counter() - t0:.1f}s")
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"[FAIL] 写入长期画像失败：{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    finally:
        p.close()


if __name__ == "__main__":
    raise SystemExit(main())
