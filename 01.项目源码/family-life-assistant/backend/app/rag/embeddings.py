"""本地 BGE 向量模型：懒加载，供 pgvector 与 PostgresStore 语义检索共用。"""

from __future__ import annotations

import logging
import threading

from langchain_core.embeddings import Embeddings

from app.config import Settings

logger = logging.getLogger(__name__)


class LazyHuggingFaceEmbeddings(Embeddings):
    """延迟加载 HuggingFaceEmbeddings。

    应用启动不为模型加载阻塞；只有在第一次向量化 / 语义检索时才加载权重。
    模型名默认 BAAI/bge-base-zh-v1.5，可通过 EMBEDDING_MODEL_PATH 指向本地目录
    （例如从魔塔社区下载后的 models/bge-base-zh-v1.5）。
    """

    def __init__(self, settings: Settings):
        self.settings = settings
        self._inner = None
        self._lock = threading.Lock()
        self._loaded_model = ""

    @property
    def loaded(self) -> bool:
        return self._inner is not None

    @property
    def model_name(self) -> str:
        return self.settings.effective_embedding_model

    def _ensure(self):
        if self._inner is not None:
            return self._inner
        with self._lock:
            if self._inner is None:
                from langchain_huggingface import HuggingFaceEmbeddings

                model_name = self.settings.effective_embedding_model
                logger.info("加载向量模型：%s（device=%s）", model_name, self.settings.embedding_device)
                self._inner = HuggingFaceEmbeddings(
                    model_name=model_name,
                    model_kwargs={"device": self.settings.embedding_device},
                    encode_kwargs={"normalize_embeddings": True},
                )
                self._loaded_model = model_name
                logger.info("向量模型加载完成")
        return self._inner

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._ensure().embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        return self._ensure().embed_query(text)
