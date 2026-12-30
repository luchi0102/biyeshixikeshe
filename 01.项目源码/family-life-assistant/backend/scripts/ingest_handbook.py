"""把《家庭生活手册》切分、向量化并写入 pgvector（只应执行一次）。"""

from __future__ import annotations

import argparse
import json
import sys
import time

from _bootstrap import PROJECT_ROOT  # noqa: F401

from app.config import get_settings
from app.rag.ingest import ingest_handbook


def main() -> int:
    parser = argparse.ArgumentParser(description="家庭资料库入库（TextLoader + 300/100 切分 + bge-base-zh-v1.5 + pgvector）")
    parser.add_argument("--reset", action="store_true", help="清空旧向量后重新入库（文档变更时使用）")
    args = parser.parse_args()
    settings = get_settings()
    print(f"LLM_MODE={settings.llm_mode}；入库使用向量模型：{settings.effective_embedding_model}")
    t0 = time.perf_counter()
    try:
        result = ingest_handbook(settings, reset=args.reset)
    except Exception as exc:  # noqa: BLE001
        print(f"[FAIL] 入库失败：{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result.as_dict(), ensure_ascii=False, indent=2))
    print(f"耗时 {time.perf_counter() - t0:.1f}s")
    return 0 if result.status in {"ingested", "skipped"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
