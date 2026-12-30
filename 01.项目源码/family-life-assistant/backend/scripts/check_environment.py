"""环境与数据库巡检：生成测试报告 / 设计文档所需的客观证据。

输出：
    docs/evidence/environment_report.txt
    docs/evidence/database_schema.json
"""

from __future__ import annotations

import importlib.metadata as md
import json
import platform
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from _bootstrap import PROJECT_ROOT  # noqa: F401

from app.config import get_settings
from app.db import connect, database_health
from app.rag.ingest import build_documents

PACKAGES = [
    "langchain",
    "langchain-core",
    "langchain-openai",
    "langchain-community",
    "langchain-postgres",
    "langchain-huggingface",
    "langchain-classic",
    "langgraph",
    "langgraph-checkpoint-postgres",
    "langmem",
    "fastmcp",
    "sentence-transformers",
    "torch",
    "psycopg",
    "pgvector",
    "fastapi",
    "uvicorn",
    "pydantic",
    "pydantic-settings",
    "python-dotenv",
    "httpx",
    "playwright",
    "pytest",
]


def main() -> int:
    settings = get_settings()
    out = PROJECT_ROOT / "docs/evidence"
    out.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    lines.append("拾光家 · 运行环境巡检报告")
    lines.append("=" * 66)
    lines.append(f"生成时间：{datetime.now(ZoneInfo(settings.timezone)).isoformat()}")
    lines.append(f"Python：{sys.version.replace(os_newline(), ' ')}")
    lines.append(f"平台：{platform.platform()}")
    lines.append("")
    lines.append("【一、关键依赖版本】")
    for name in PACKAGES:
        try:
            lines.append(f"  {name:<30} {md.version(name)}")
        except Exception:
            lines.append(f"  {name:<30} (未安装/可选)")
    lines.append("")
    lines.append("【二、配置快照（已脱敏）】")
    for k, v in settings.public_summary().items():
        lines.append(f"  {k:<26} {v}")
    lines.append(f"  {'DATABASE_URL':<26} {settings.postgres_dsn}")
    lines.append(f"  {'embedding_path':<26} {settings.effective_embedding_model}")
    lines.append(f"  {'reranker_path':<26} {settings.effective_reranker_model}")
    lines.append(f"  {'api_key_configured':<26} {bool(settings.api_key)}")
    lines.append("")
    lines.append("【三、数据文件与切分】")
    docs, manifest = build_documents(settings)
    lines.append(f"  手册：{settings.handbook_file}")
    lines.append(f"  源文件字符数：{manifest['source_chars']}，汉字数：{manifest['chinese_chars']}")
    lines.append(f"  章/节/切片：{manifest['chapters']} / {manifest['sections']} / {manifest['chunk_count']}")
    lines.append(f"  chunk_size={manifest['chunk_size']}，chunk_overlap={manifest['chunk_overlap']}")
    lines.append(f"  separators={manifest['separators']}")
    lines.append(f"  family_members.json：{settings.members_file.exists()}；home_config.json：{settings.home_config_file.exists()}")
    lines.append("")
    lines.append("【四、PostgreSQL + pgvector】")
    health = database_health(settings)
    lines.append(json.dumps(health, ensure_ascii=False, indent=2))
    lines.append("")
    lines.append("【五、表结构与索引】")
    schema: dict = {"tables": [], "generated_at": datetime.now(ZoneInfo(settings.timezone)).isoformat()}
    try:
        from psycopg.rows import dict_row

        with connect(settings) as conn:
            tables = [
                r[0]
                for r in conn.execute(
                    "SELECT table_name FROM information_schema.tables WHERE table_schema='public' ORDER BY table_name"
                ).fetchall()
            ]
            for t in tables:
                cols = conn.execute(
                    "SELECT column_name, data_type, udt_name, is_nullable FROM information_schema.columns "
                    "WHERE table_schema='public' AND table_name=%s ORDER BY ordinal_position",
                    (t,),
                ).fetchall()
                idx = conn.execute(
                    "SELECT indexname, indexdef FROM pg_indexes WHERE schemaname='public' AND tablename=%s ORDER BY indexname",
                    (t,),
                ).fetchall()
                row = conn.execute(
                    f'SELECT COUNT(*) FROM "{t}"'  # noqa: S608 - 表名来自 information_schema
                ).fetchone()
                item = {
                    "name": t,
                    "rows": int(row[0]),
                    "columns": [
                        {"name": c[0], "type": c[1], "udt": c[2], "nullable": c[3] == "YES"} for c in cols
                    ],
                    "indexes": [{"name": i[0], "definition": i[1]} for i in idx],
                }
                schema["tables"].append(item)
                lines.append(f"  {t}（{item['rows']} 行）")
                for c in item["columns"]:
                    lines.append(f"    - {c['name']}: {c['type']} / {c['udt']}{' NULL' if c['nullable'] else ' NOT NULL'}")
                for i in item["indexes"]:
                    lines.append(f"    idx {i['name']}: {i['definition'][:160]}")
    except Exception as exc:  # noqa: BLE001
        lines.append(f"  [读取表结构失败] {type(exc).__name__}: {exc}")
    lines.append("")
    lines.append("【六、可用性判断】")
    lines.append(f"  数据库连接：{'OK' if health.get('connected') else 'FAIL'}")
    lines.append(f"  向量扩展：{health.get('vector_extension')}")
    lines.append(f"  向量切片：{health.get('chunk_count')}；长期画像：{health.get('memory_count')}；会话 thread：{health.get('checkpoint_threads')}")
    lines.append(f"  langchain_metadata 类型：{health.get('metadata_type')}")
    lines.append(f"  当前模型模式：{settings.llm_mode}（{'离线演示，不调用远端模型' if settings.llm_mode == 'scripted' else '真实大模型'}）")
    lines.append("")
    lines.append("说明：本报告由 backend/scripts/check_environment.py 自动生成；不包含 API Key / SMTP 授权码。")

    report = "\n".join(lines)
    (out / "environment_report.txt").write_text(report, encoding="utf-8")
    (out / "database_schema.json").write_text(json.dumps(schema, ensure_ascii=False, indent=2), encoding="utf-8")
    print(report)
    return 0


def os_newline() -> str:
    import os

    return os.linesep


if __name__ == "__main__":
    raise SystemExit(main())
