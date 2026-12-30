"""pytest 公共夹具。

测试默认使用 LLM_MODE=scripted + WEATHER_MODE=mock，保证离线可复现；
pgvector / BGE 向量化 / BGE 重排 / PostgresSaver / PostgresStore / langmem 均真实运行。
运行前请确认 PostgreSQL 已启动并执行过 `python backend/scripts/bootstrap_demo.py`。
"""

from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path

import pytest

# 必须在导入 app.config 之前覆盖为可复现的测试模式
os.environ["LLM_MODE"] = "scripted"
os.environ["WEATHER_MODE"] = "mock"
os.environ["CALLBACK_LOGGING"] = "false"
os.environ["HF_HUB_OFFLINE"] = "1"

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def uid(prefix: str = "pytest") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


@pytest.fixture(scope="session")
def settings():
    from app.config import get_settings
    from app.db import db_reachable, table_count

    s = get_settings()
    if not db_reachable(s):
        pytest.skip("PostgreSQL 不可用：请先启动数据库（docker compose up -d 或本地集群）")
    if table_count(s, s.rag_table_name) == 0:
        pytest.skip("向量表为空：请先运行 `python backend/scripts/bootstrap_demo.py`")
    return s


@pytest.fixture(scope="session")
def client(settings):
    """真实 FastAPI 应用 + TestClient；所有测试共享同一个 AppState / 模型实例。"""
    from fastapi.testclient import TestClient

    from app.main import create_app

    app = create_app(settings)
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def state(client):
    return client.app.state.ctx
