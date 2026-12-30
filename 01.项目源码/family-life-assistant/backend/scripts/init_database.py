"""一次性初始化 PostgreSQL + pgvector + checkpoint/store 表。

用法：
    python backend/scripts/init_database.py
    python backend/scripts/init_database.py --reset   # 清空应用表后重建（演示重置，慎用）
"""

from __future__ import annotations

import argparse
import json
import sys

from _bootstrap import PROJECT_ROOT  # noqa: F401

from app.config import get_settings
from app.db import bootstrap_database


def main() -> int:
    parser = argparse.ArgumentParser(description="初始化拾光家数据库表（幂等）")
    parser.add_argument("--reset", action="store_true", help="删除向量表、checkpoint 表、store 表后重建（会清空记忆）")
    args = parser.parse_args()
    settings = get_settings()
    try:
        info = bootstrap_database(settings, reset=args.reset)
    except Exception as exc:  # noqa: BLE001
        print(f"[FAIL] 初始化失败：{exc}", file=sys.stderr)
        return 1
    print(json.dumps(info, ensure_ascii=False, indent=2))
    print("数据库初始化完成。下一步：")
    print("  python backend/scripts/ingest_handbook.py")
    print("  python backend/scripts/seed_memory.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
