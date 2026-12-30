"""PGVectorStore 封装：k=20 粗召回与检索结果解析。"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from langchain_core.documents import Document
from langchain_postgres import PGEngine, PGVectorStore

from app.config import Settings
from app.rag.embeddings import LazyHuggingFaceEmbeddings

logger = logging.getLogger(__name__)

_NAMESPACE = uuid.UUID("4fd3ecae-3b4f-4f5e-9e7a-4c13c5a8b001")


def chunk_uuid(chunk_id: str) -> str:
    """将可读的 chunk_id 映射为稳定的 UUID 主键，重复入库不会变化。"""
    return str(uuid.uuid5(_NAMESPACE, chunk_id))


class RAGVectorStoreManager:
    def __init__(self, settings: Settings, embeddings: LazyHuggingFaceEmbeddings):
        self.settings = settings
        self.embeddings = embeddings
        self._engine: PGEngine | None = None
        self._store: PGVectorStore | None = None

    def get_store(self) -> PGVectorStore:
        if self._store is None:
            logger.info("连接 pgvector 向量表：%s", self.settings.rag_table_name)
            self._engine = PGEngine.from_connection_string(self.settings.sqlalchemy_async_url)
            # 注意：新版 langchain-postgres 的 PGVectorStore.create 是 async 类方法；
            # 同步 FastAPI/CLI 路径应使用官方提供的 create_sync（课程踩坑点之一）。
            self._store = PGVectorStore.create_sync(
                engine=self._engine,
                embedding_service=self.embeddings,
                table_name=self.settings.rag_table_name,
                k=self.settings.rag_coarse_k,
            )
        return self._store

    def add_documents(self, documents: list[Document]) -> list[str]:
        ids = [chunk_uuid(str(doc.metadata.get("chunk_id") or i)) for i, doc in enumerate(documents)]
        self.get_store().add_documents(documents, ids=ids)
        return ids

    def similarity_search_with_score(self, query: str, k: int | None = None) -> list[tuple[Document, float]]:
        """返回 (Document, cosine_distance)，距离越小越相似。"""
        store = self.get_store()
        return store.similarity_search_with_score(query, k=k or self.settings.rag_coarse_k)

    def similarity_search_by_vector_with_score(
        self, embedding: list[float], k: int | None = None
    ) -> list[tuple[Document, float]]:
        """用已算好的查询向量粗召回，便于分别统计 embedding 与检索耗时。"""
        store = self.get_store()
        return store.similarity_search_with_score_by_vector(embedding, k=k or self.settings.rag_coarse_k)

    def count(self) -> int:
        from app.db import table_count

        return table_count(self.settings, self.settings.rag_table_name)
