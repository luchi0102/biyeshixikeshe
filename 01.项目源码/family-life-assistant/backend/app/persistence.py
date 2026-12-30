"""记忆持久化：checkpointer（短记忆/完整对话）与 store（长期画像）严格分离。

- 短记忆 / 持久化：InMemorySaver 或 PostgresSaver，按 thread_id 隔离，保存完整消息。
- 长期画像：InMemoryStore 或 PostgresStore + langmem 工具，按 namespace 隔离，
  只记录不易改变的成员画像；不保存完整对话，也不能替代 checkpointer。
"""

from __future__ import annotations

import logging
import uuid
from contextlib import ExitStack
from datetime import datetime
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.store.memory import InMemoryStore

from app.config import Settings
from app.rag.embeddings import LazyHuggingFaceEmbeddings

logger = logging.getLogger(__name__)

PROFILE_COLLECTION = "family_profiles"
_SEED_NAMESPACE = uuid.UUID("a3312708-3d59-4b08-9e07-b61144b84b02")

# 初始用户画像：每条都是“稳定偏好 / 健康信息”，符合长记忆边界。
SEED_PROFILE_MEMORIES: dict[str, list[str]] = {
    "dad": [
        "爸爸不吃辣，偏爱清淡家常菜。",
        "爸爸周末喜欢晨跑，是家庭记账负责人。",
    ],
    "mom": [
        "妈妈对花粉过敏，春季外出会戴口罩。",
        "妈妈喜欢白百合、烘焙和养绿植。",
    ],
    "child": [
        "孩子周三 17:30 有钢琴课。",
        "孩子对芒果过敏，不吃香菜，最喜欢番茄牛腩。",
    ],
    "grandpa": [
        "爷爷有高血压，每天早餐后服苯磺酸氨氯地平片 5mg，饮食要少盐。",
        "爷爷每月最后一个周五上午到社区医院复诊续方。",
    ],
    "grandma": [
        "奶奶有 2 型糖尿病，每天早、晚餐后服二甲双胍片 0.5g。",
        "奶奶对青霉素过敏，就诊时要主动告知医生。",
    ],
}


def profile_namespace(member_id: str) -> tuple[str, str]:
    return (PROFILE_COLLECTION, member_id)


def _item_to_dict(item: Any) -> dict[str, Any]:
    value = getattr(item, "value", item)
    content = ""
    if isinstance(value, dict):
        content = str(value.get("content") or value.get("text") or "")
    elif isinstance(value, str):
        content = value
    return {
        "memory_id": getattr(item, "key", ""),
        "content": content,
        "created_at": getattr(item, "created_at", None),
        "updated_at": getattr(item, "updated_at", None),
    }


def _ts(value: Any) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value) if value is not None else ""


class Persistence:
    """管理 checkpointer 与 long-term store 的生命周期。"""

    def __init__(self, settings: Settings, embeddings: LazyHuggingFaceEmbeddings | None = None):
        self.settings = settings
        self.embeddings = embeddings
        self.checkpointer: Any = None
        self.store: Any = None
        self._stack = ExitStack()
        self._initialized = False
        self.checkpointer_kind = settings.checkpointer_backend
        self.store_kind = settings.long_term_backend

    def initialize(self) -> None:
        if self._initialized:
            return
        self._init_checkpointer()
        self._init_store()
        self._initialized = True

    def _init_checkpointer(self) -> None:
        if self.settings.checkpointer_backend == "postgres":
            from langgraph.checkpoint.postgres import PostgresSaver

            saver = self._stack.enter_context(PostgresSaver.from_conn_string(self.settings.postgres_dsn))
            saver.setup()
            self.checkpointer = saver
            self.checkpointer_kind = "postgres"
            logger.info("checkpointer=PostgresSaver（thread_id 隔离；重启后保留完整对话）")
        else:
            self.checkpointer = InMemorySaver()
            self.checkpointer_kind = "memory"
            logger.info("checkpointer=InMemorySaver（进程内短记忆；重启清空）")

    def _init_store(self) -> None:
        index = {
            "dims": self.settings.embedding_dimension,
            "embed": self.embeddings,
            "fields": ["content"],
        }
        if self.settings.long_term_backend == "postgres":
            from langgraph.store.postgres import PostgresStore

            store = self._stack.enter_context(
                PostgresStore.from_conn_string(self.settings.postgres_dsn, index=index)
            )
            store.setup()
            self.store = store
            self.store_kind = "postgres"
            logger.info("long-term store=PostgresStore + langmem（namespace=%s）", PROFILE_COLLECTION)
        else:
            self.store = InMemoryStore(index=index)
            self.store_kind = "memory"
            logger.info("long-term store=InMemoryStore + langmem（进程内）")

    def close(self) -> None:
        self._stack.close()
        self.checkpointer = None
        self.store = None
        self._initialized = False

    # ------------------------------------------------------------------ #
    # 长期画像（store）
    # ------------------------------------------------------------------ #
    def list_profiles(self, member_id: str, limit: int = 100) -> list[dict[str, Any]]:
        self.initialize()
        items = self.store.search(profile_namespace(member_id), limit=limit)
        out = [_item_to_dict(i) for i in items]
        out.sort(key=lambda x: _ts(x.get("created_at")))
        return out

    def search_profiles(self, member_id: str, query: str, limit: int = 5) -> list[dict[str, Any]]:
        self.initialize()
        items = self.store.search(profile_namespace(member_id), query=query, limit=limit)
        return [_item_to_dict(i) for i in items]

    def profile_counts(self) -> dict[str, int]:
        self.initialize()
        counts: dict[str, int] = {}
        for member_id in ("dad", "mom", "child", "grandpa", "grandma"):
            try:
                counts[member_id] = len(self.list_profiles(member_id))
            except Exception:
                counts[member_id] = 0
        return counts

    def total_memories(self) -> int:
        try:
            return sum(self.profile_counts().values())
        except Exception:
            return 0

    def recent_profiles(self, limit: int = 4) -> list[dict[str, Any]]:
        """首页“最近家庭画像”：跨成员取最新记忆。"""
        self.initialize()
        rows: list[dict[str, Any]] = []
        for member_id in ("dad", "mom", "child", "grandpa", "grandma"):
            try:
                for item in self.list_profiles(member_id):
                    rows.append({"member_id": member_id, **item})
            except Exception:
                continue
        rows.sort(key=lambda r: _ts(r.get("updated_at") or r.get("created_at")), reverse=True)
        return rows[:limit]

    def seed_profiles(self) -> dict[str, int]:
        """幂等写入初始画像；已存在同内容则跳过。"""
        self.initialize()
        added: dict[str, int] = {}
        for member_id, contents in SEED_PROFILE_MEMORIES.items():
            existing = {x["content"] for x in self.list_profiles(member_id)}
            count = 0
            for content in contents:
                if content in existing:
                    continue
                key = str(uuid.uuid5(_SEED_NAMESPACE, f"{member_id}:{content}"))
                self.store.put(profile_namespace(member_id), key, {"content": content})
                count += 1
            added[member_id] = count
        return added
