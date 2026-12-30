"""数据库检查与一次性初始化。

- PostgreSQL + pgvector 扩展（Docker 推荐：pgvector/pgvector:pg17）
- PGEngine.init_vectorstore_table() 仅在向量表不存在时调用一次（overwrite=False）
- 手动把 langchain_metadata 从 JSON 迁移为 JSONB（中文与结构化检索更稳妥）
- PostgresSaver.setup() / PostgresStore.setup() 初始化 checkpoint / store 表
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Any, Iterator
from urllib.parse import urlparse

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from app.config import Settings

logger = logging.getLogger(__name__)

_SAFE_IDENT = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_")


def _ident(name: str) -> str:
    if not name or any(c not in _SAFE_IDENT for c in name):
        raise ValueError(f"非法标识符：{name!r}")
    return name


@contextmanager
def connect(settings: Settings, *, timeout: int = 4) -> Iterator[psycopg.Connection]:
    conn = psycopg.connect(settings.postgres_dsn, connect_timeout=timeout, autocommit=True)
    try:
        yield conn
    finally:
        conn.close()


def db_reachable(settings: Settings, timeout: int = 2) -> bool:
    try:
        with connect(settings, timeout=timeout) as conn:
            conn.execute("SELECT 1")
        return True
    except Exception:
        return False


def scalar(settings: Settings, query: str, params: tuple = ()) -> Any:
    with connect(settings) as conn:
        row = conn.execute(query, params).fetchone()
        return row[0] if row else None


def table_count(settings: Settings, table: str) -> int:
    _ident(table)
    try:
        with connect(settings) as conn:
            row = conn.execute(
                sql.SQL("SELECT COUNT(*) FROM {}").format(sql.Identifier(table))
            ).fetchone()
            return int(row[0]) if row else 0
    except Exception:
        return 0


def table_exists(settings: Settings, table: str) -> bool:
    try:
        return bool(scalar(settings, "SELECT to_regclass(%s) IS NOT NULL", (f"public.{_ident(table)}",)))
    except Exception:
        return False


def column_data_type(settings: Settings, table: str, column: str) -> str | None:
    try:
        return scalar(
            settings,
            "SELECT data_type FROM information_schema.columns WHERE table_schema='public' AND table_name=%s AND column_name=%s",
            (table, column),
        )
    except Exception:
        return None


def database_health(settings: Settings) -> dict[str, Any]:
    """健康检查用的只读快照；数据库不可用时返回 connected=False，不抛异常。"""
    result: dict[str, Any] = {
        "connected": False,
        "kind": "postgresql",
        "vector_extension": None,
        "chunk_count": 0,
        "memory_count": 0,
        "checkpoint_threads": 0,
        "metadata_type": None,
    }
    try:
        with connect(settings, timeout=3) as conn:
            result["connected"] = True
            row = conn.execute("SELECT extversion FROM pg_extension WHERE extname='vector'").fetchone()
            result["vector_extension"] = row[0] if row else None
            if table_exists(settings, settings.rag_table_name):
                result["chunk_count"] = table_count(settings, settings.rag_table_name)
                result["metadata_type"] = column_data_type(settings, settings.rag_table_name, "langchain_metadata")
            for key, table in (("memory_count", "store"), ("checkpoint_threads", "checkpoints")):
                if table_exists(settings, table):
                    if table == "checkpoints":
                        row = conn.execute("SELECT COUNT(DISTINCT thread_id) FROM checkpoints").fetchone()
                        result[key] = int(row[0]) if row else 0
                    else:
                        row = conn.execute("SELECT COUNT(*) FROM store").fetchone()
                        result[key] = int(row[0]) if row else 0
    except Exception as exc:  # noqa: BLE001
        logger.debug("数据库健康检查失败：%s", exc)
    return result


def build_sqlalchemy_url(settings: Settings) -> str:
    return settings.sqlalchemy_async_url


def make_vector_table(settings: Settings) -> dict[str, Any]:
    """创建向量表（若不存在）；随后把 langchain_metadata 从 JSON 改为 JSONB。"""
    from langchain_postgres import PGEngine

    table = _ident(settings.rag_table_name)
    created = False
    if not table_exists(settings, table):
        logger.info("向量表 %s 不存在，调用 PGEngine.init_vectorstore_table 创建（仅一次）", table)
        engine = PGEngine.from_connection_string(build_sqlalchemy_url(settings))
        engine.init_vectorstore_table(
            table_name=table,
            vector_size=settings.embedding_dimension,
            metadata_json_column="langchain_metadata",
            overwrite_existing=False,
            store_metadata=True,
        )
        created = True
    # 要求：langchain_metadata 字段由 json 改为 jsonb（PGEngine 默认建为 JSON）
    current_type = column_data_type(settings, table, "langchain_metadata")
    with connect(settings) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        if current_type != "jsonb":
            conn.execute(
                sql.SQL("ALTER TABLE {} ALTER COLUMN langchain_metadata TYPE jsonb USING langchain_metadata::jsonb").format(
                    sql.Identifier(table)
                )
            )
            logger.info("已把 %s.langchain_metadata 从 %s 改为 jsonb", table, current_type)
        conn.execute(
            sql.SQL("CREATE INDEX IF NOT EXISTS {} ON {} USING hnsw (embedding vector_cosine_ops)").format(
                sql.Identifier(f"{table}_embedding_hnsw"), sql.Identifier(table)
            )
        )
    return {"table": table, "created": created, "metadata_type": column_data_type(settings, table, "langchain_metadata")}


def setup_checkpointer(settings: Settings) -> None:
    from langgraph.checkpoint.postgres import PostgresSaver

    with PostgresSaver.from_conn_string(settings.postgres_dsn) as saver:
        saver.setup()
    logger.info("PostgresSaver.setup() 完成")


class _BootstrapEmbeddings:
    """仅用于一次性建表迁移，不计算真实向量；运行时用真实 BGE 嵌入。"""

    def __init__(self, dims: int):
        self.dims = dims

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[0.0] * self.dims for _ in texts]

    def embed_query(self, text: str) -> list[float]:
        return [0.0] * self.dims


def setup_store(settings: Settings) -> None:
    from langgraph.store.postgres import PostgresStore

    with PostgresStore.from_conn_string(
        settings.postgres_dsn,
        index={"dims": settings.embedding_dimension, "embed": _BootstrapEmbeddings(settings.embedding_dimension), "fields": ["content"]},
    ) as store:
        store.setup()
    logger.info("PostgresStore.setup() 完成")


def _reset_tables(settings: Settings) -> None:
    """显式 --reset 时才删除应用表；用于清空演示数据后重新初始化。"""
    tables = [
        _ident(settings.rag_table_name),
        "checkpoint_writes",
        "checkpoint_blobs",
        "checkpoints",
        "checkpoint_migrations",
        "store_vectors",
        "store",
        "store_migrations",
        "vector_migrations",
    ]
    with connect(settings) as conn:
        for t in tables:
            conn.execute(sql.SQL("DROP TABLE IF EXISTS {} CASCADE").format(sql.Identifier(t)))
    logger.warning("已删除应用表：%s", ", ".join(tables))


def bootstrap_database(settings: Settings, *, reset: bool = False) -> dict[str, Any]:
    """初始化数据库：扩展、向量表、checkpoint 表、store 表。

    默认幂等：向量表已存在时不会再次调用 init_vectorstore_table（不重复造表/造数据）。
    """
    if not db_reachable(settings, timeout=5):
        raise RuntimeError(
            "无法连接 PostgreSQL。请确认 DATABASE_URL 正确，并已执行 docker compose up -d（或本地 PostgreSQL 已启动）。"
        )
    parsed = urlparse(settings.postgres_dsn)
    logger.info("目标数据库：%s@%s:%s/%s", parsed.username, parsed.hostname, parsed.port, parsed.path.lstrip("/"))
    with connect(settings) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    if reset:
        _reset_tables(settings)
    vector_info = make_vector_table(settings)
    setup_checkpointer(settings)
    setup_store(settings)
    return {
        "database": f"{parsed.hostname}:{parsed.port}/{parsed.path.lstrip('/')}",
        "vector": vector_info,
        "checkpointer": "postgres",
        "store": "postgres",
    }
