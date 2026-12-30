"""重排序：CrossEncoderReranker + BAAI/bge-reranker-v2-m3（top_n=5）。

LangChain 的 ``CrossEncoderReranker`` 默认只返回文档、不保留分数；这里继承它并
提供 ``rank_with_scores``，在保持 same top_n / model.score 语义的同时保留
原始 logit 与 sigmoid 后的 0–1 分数，供接口和前端展示。
"""

from __future__ import annotations

import logging
import math
import threading
from dataclasses import dataclass
from typing import Sequence

from langchain_classic.retrievers.document_compressors import CrossEncoderReranker
from langchain_community.cross_encoders import HuggingFaceCrossEncoder
from langchain_core.documents import Document

from app.config import Settings

logger = logging.getLogger(__name__)


@dataclass
class RerankHit:
    document: Document
    score: float  # sigmoid(logit)，0–1，用于展示与阈值
    logit: float  # BGE reranker 原始输出


class ScoredCrossEncoderReranker(CrossEncoderReranker):
    """在 CrossEncoderReranker 基础上保留排序分数。"""

    def rank_with_scores(self, documents: Sequence[Document], query: str) -> list[RerankHit]:
        if not documents:
            return []
        pairs = [(query, doc.page_content) for doc in documents]
        raw_scores = self.model.score(pairs)
        hits: list[RerankHit] = []
        for doc, raw in zip(documents, raw_scores, strict=False):
            logit = float(raw)
            score = 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, logit))))
            hits.append(RerankHit(document=doc, score=score, logit=logit))
        hits.sort(key=lambda h: h.logit, reverse=True)
        return hits[: self.top_n]


class LazyBGEReranker:
    """懒加载 BGE CrossEncoder；GPU 可用时自动使用 GPU，否则 CPU。"""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._reranker: ScoredCrossEncoderReranker | None = None
        self._lock = threading.Lock()
        self._device = ""

    @property
    def loaded(self) -> bool:
        return self._reranker is not None

    def _resolve_device(self) -> str:
        preferred = (self.settings.reranker_device or "auto").lower()
        if preferred in {"cpu", "cuda"}:
            if preferred == "cuda":
                try:
                    import torch

                    if not torch.cuda.is_available():
                        logger.warning("RERANKER_DEVICE=cuda 但当前无可用 GPU，回退 CPU")
                        return "cpu"
                except Exception:
                    return "cpu"
            return preferred
        try:
            import torch

            return "cuda" if torch.cuda.is_available() else "cpu"
        except Exception:
            return "cpu"

    def _ensure(self) -> ScoredCrossEncoderReranker:
        if self._reranker is not None:
            return self._reranker
        with self._lock:
            if self._reranker is None:
                model_name = self.settings.effective_reranker_model
                device = self._resolve_device()
                self._device = device
                logger.info("加载重排序模型：%s（device=%s）", model_name, device)
                cross_encoder = HuggingFaceCrossEncoder(
                    model_name=model_name,
                    model_kwargs={"device": device},
                )
                self._reranker = ScoredCrossEncoderReranker(
                    model=cross_encoder,
                    top_n=self.settings.rag_top_n,
                )
                logger.info("重排序模型加载完成")
        return self._reranker

    def rerank(self, documents: Sequence[Document], query: str, top_n: int | None = None) -> list[RerankHit]:
        reranker = self._ensure()
        reranker.top_n = int(top_n or self.settings.rag_top_n)
        return reranker.rank_with_scores(documents, query)

    @property
    def device(self) -> str:
        return self._device or "unloaded"
