"""RAG 主编排：粗召回 k=20 → CrossEncoder 精排 top_n=5 → 标签防注入 → LCEL 生成。"""

from __future__ import annotations

import logging
import re
import time
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from langchain_core.documents import Document
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

from app.config import Settings
from app.guard import FALLBACK_ANSWER, detect_injection, escape_prompt_content
from app.llm import LLMConfigurationError, build_chat_model
from app.rag.embeddings import LazyHuggingFaceEmbeddings
from app.rag.prompts import RAG_SYSTEM_PROMPT, RAG_USER_TEMPLATE, format_context
from app.rag.reranker import LazyBGEReranker
from app.rag.vector_store import RAGVectorStoreManager
from app.services.bills import get_upcoming_events

logger = logging.getLogger(__name__)


class RAGUnavailableError(RuntimeError):
    """RAG 依赖（模型 / 数据库 / LLM）不可用。"""


def _short_snippet(text: str, limit: int = 160) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _display_title(chapter: str) -> str:
    return re.sub(r"^第[一二三四五六七八九十百零〇\d]+章\s*", "", chapter or "").strip() or "家庭资料库"


def _body(doc: Document) -> str:
    """去掉入库时加在 chunk 开头的「章节 · 小节」前缀，展示正文。"""
    content = doc.page_content or ""
    chapter = str(doc.metadata.get("chapter", ""))
    section = str(doc.metadata.get("section", ""))
    prefix = f"{chapter} · {section}\n"
    if prefix and content.startswith(prefix):
        return content[len(prefix) :].strip()
    return content.strip()


class RAGService:
    def __init__(
        self,
        settings: Settings,
        embeddings: LazyHuggingFaceEmbeddings,
        vector_manager: RAGVectorStoreManager,
        reranker: LazyBGEReranker,
    ):
        self.settings = settings
        self.embeddings = embeddings
        self.vector_manager = vector_manager
        self.reranker = reranker
        self._chain = None
        self._prompt: ChatPromptTemplate | None = None
        self._llm_error: str | None = None

    @property
    def prompt(self) -> ChatPromptTemplate:
        if self._prompt is None:
            self._prompt = ChatPromptTemplate.from_messages(
                [
                    ("system", RAG_SYSTEM_PROMPT),
                    ("human", RAG_USER_TEMPLATE),
                ]
            )
        return self._prompt

    def _get_chain(self):
        """LCEL：prompt | llm | StrOutputParser()；按需构建，失败给出可读错误。"""
        if self._chain is not None:
            return self._chain
        try:
            llm = build_chat_model(self.settings)
        except LLMConfigurationError as exc:
            self._llm_error = str(exc)
            raise RAGUnavailableError(str(exc)) from exc
        self._chain = self.prompt | llm | StrOutputParser()
        return self._chain

    # ------------------------------------------------------------------ #
    # 源数据转换
    # ------------------------------------------------------------------ #
    def _source_from_hit(self, hit: Any, index: int, vector_map: dict[str, float]) -> dict[str, Any]:
        doc: Document = hit.document
        md = doc.metadata or {}
        chunk_id = str(md.get("chunk_id") or "")
        body = _body(doc)
        chapter = str(md.get("chapter") or "")
        section_id = str(md.get("section_id") or "")
        section_name = str(md.get("section") or "")
        section_label = f"{section_id} {section_name}".strip()
        return {
            "index": index,
            "chunk_id": chunk_id,
            "title": _display_title(chapter),
            "chapter": chapter,
            "section": section_label,
            "tags": list(md.get("tags") or []),
            "snippet": _short_snippet(body),
            "content": body,
            "vector_score": round(float(vector_map.get(chunk_id, 0.0)), 4),
            "rerank_score": round(float(hit.score), 4),
            "rerank_logit": round(float(hit.logit), 4),
        }

    def _coarse_item(self, doc: Document, rank: int, distance: float) -> dict[str, Any]:
        md = doc.metadata or {}
        chunk_id = str(md.get("chunk_id") or "")
        chapter = str(md.get("chapter") or "")
        section_label = f"{md.get('section_id', '')} {md.get('section', '')}".strip()
        body = _body(doc)
        similarity = max(0.0, min(1.0, 1.0 - float(distance)))
        return {
            "rank": rank,
            "chunk_id": chunk_id,
            "title": _display_title(chapter),
            "chapter": chapter,
            "section": section_label,
            "tags": list(md.get("tags") or []),
            "snippet": _short_snippet(body),
            "content": body,
            "vector_score": round(similarity, 4),
        }

    # ------------------------------------------------------------------ #
    # 主流程
    # ------------------------------------------------------------------ #
    def ask(self, question: str, *, top_n: int | None = None) -> dict[str, Any]:
        question = (question or "").strip()
        if not question:
            raise ValueError("问题不能为空")
        mode = self.settings.llm_mode
        injection_suspected = detect_injection(question)
        safe_question = escape_prompt_content(question)
        coarse_k = self.settings.rag_coarse_k
        top_n = int(top_n or self.settings.rag_top_n)
        t0 = time.perf_counter()
        timings: dict[str, int] = {}

        # 1) 查询向量
        t = time.perf_counter()
        try:
            query_vector = self.embeddings.embed_query(question)
        except Exception as exc:  # noqa: BLE001
            raise RAGUnavailableError(f"向量模型不可用：{type(exc).__name__}: {str(exc)[:160]}") from exc
        timings["embed"] = int((time.perf_counter() - t) * 1000)

        # 2) PGVectorStore 粗召回 k=20（余弦距离）
        t = time.perf_counter()
        try:
            raw_hits = self.vector_manager.similarity_search_by_vector_with_score(query_vector, k=coarse_k)
        except Exception as exc:  # noqa: BLE001
            raise RAGUnavailableError(f"向量检索不可用：{type(exc).__name__}: {str(exc)[:160]}") from exc
        timings["coarse"] = int((time.perf_counter() - t) * 1000)

        coarse: list[dict[str, Any]] = []
        vector_by_chunk: dict[str, float] = {}
        docs: list[Document] = []
        seen: set[str] = set()
        for i, (doc, distance) in enumerate(raw_hits, 1):
            cid = str((doc.metadata or {}).get("chunk_id") or "")
            if cid and cid in seen:
                continue
            seen.add(cid)
            item = self._coarse_item(doc, i, distance)
            coarse.append(item)
            docs.append(doc)
            vector_by_chunk[cid] = item["vector_score"]

        if not docs:
            timings["rerank"] = 0
            timings["generate"] = 0
            timings["total"] = int((time.perf_counter() - t0) * 1000)
            return self._fallback_payload(question, coarse, [], timings, injection_suspected)

        # 3) CrossEncoder 精排 top_n=5
        t = time.perf_counter()
        try:
            hits = self.reranker.rerank(docs, question, top_n=top_n)
        except Exception as exc:  # noqa: BLE001
            raise RAGUnavailableError(f"重排序模型不可用：{type(exc).__name__}: {str(exc)[:160]}") from exc
        timings["rerank"] = int((time.perf_counter() - t) * 1000)
        reranked = [self._source_from_hit(hit, idx, vector_by_chunk) for idx, hit in enumerate(hits, 1)]

        # 4) 真实模型模式下用重排阈值挡掉明显无关问题；离线模式由证据约束模板把关。
        if mode == "openai" and self.settings.rag_gate_enabled and reranked:
            top_score = float(reranked[0]["rerank_score"])
            if top_score < self.settings.reranker_score_threshold:
                logger.info(
                    "RAG gate 拦截：top rerank_score=%.4f < threshold=%.4f，问题=%r",
                    top_score,
                    self.settings.reranker_score_threshold,
                    question[:80],
                )
                timings["generate"] = 0
                timings["total"] = int((time.perf_counter() - t0) * 1000)
                return self._fallback_payload(question, coarse, reranked, timings, injection_suspected)

        # 5) 标签包裹 + 防注入提示词 + LCEL 链
        context_items = [
            {
                "index": item["index"],
                "chapter": escape_prompt_content(item["chapter"]),
                "section": escape_prompt_content(item["section"]),
                "content": escape_prompt_content(item["content"]),
            }
            for item in reranked
        ]
        context = format_context(context_items)

        t = time.perf_counter()
        try:
            chain = self._get_chain()
            raw_answer = chain.invoke({"question": safe_question, "context": context})
        except RAGUnavailableError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise RAGUnavailableError(f"回答生成失败：{type(exc).__name__}: {str(exc)[:200]}") from exc
        timings["generate"] = int((time.perf_counter() - t) * 1000)
        answer = str(raw_answer or "").strip()

        # 6) 固定拒答判定：模型没有依据 / 输出固定句时，清空 sources
        fallback = (not answer) or (FALLBACK_ANSWER in answer)
        timings["total"] = int((time.perf_counter() - t0) * 1000)
        if fallback:
            return self._fallback_payload(question, coarse, reranked, timings, injection_suspected)

        # 统一正文引用编号：sources 与 rerank 的 index 一致
        sources = [
            {
                "index": item["index"],
                "chunk_id": item["chunk_id"],
                "title": item["title"],
                "chapter": item["chapter"],
                "section": item["section"],
                "snippet": item["snippet"],
                "content": item["content"],
                "vector_score": item["vector_score"],
                "rerank_score": item["rerank_score"],
                "rerank_logit": item["rerank_logit"],
            }
            for item in reranked
        ]
        return {
            "question": question,
            "answer": answer,
            "grounded": True,
            "fallback": False,
            "sources": sources,
            "coarse": coarse,
            "rerank": reranked,
            "timings_ms": timings,
            "mode": mode,
            "injection_suspected": bool(injection_suspected),
        }

    def _fallback_payload(
        self,
        question: str,
        coarse: list[dict[str, Any]],
        reranked: list[dict[str, Any]],
        timings: dict[str, int],
        injection_suspected: bool,
    ) -> dict[str, Any]:
        return {
            "question": question,
            "answer": FALLBACK_ANSWER,
            "grounded": False,
            "fallback": True,
            "sources": [],
            "coarse": coarse,
            "rerank": reranked,
            "timings_ms": timings,
            "mode": self.settings.llm_mode,
            "injection_suspected": bool(injection_suspected),
        }

    # ------------------------------------------------------------------ #
    # 供 Agent 工具使用的紧凑结果
    # ------------------------------------------------------------------ #
    def ask_for_tool(self, question: str) -> dict[str, Any]:
        result = self.ask(question)
        return {
            "answer": result["answer"],
            "grounded": result["grounded"],
            "fallback": result["fallback"],
            "sources": [
                {
                    "index": s["index"],
                    "chunk_id": s["chunk_id"],
                    "title": s["title"],
                    "section": s["section"],
                    "snippet": s["snippet"],
                    "rerank_score": s["rerank_score"],
                }
                for s in result["sources"]
            ],
            "injection_suspected": result["injection_suspected"],
        }

    # ------------------------------------------------------------------ #
    # 资料库概览
    # ------------------------------------------------------------------ #
    def overview(self) -> dict[str, Any]:
        from app.rag.ingest import build_documents

        docs, manifest = build_documents(self.settings)
        chapter_map: dict[str, dict[str, Any]] = {}
        for doc in docs:
            md = doc.metadata or {}
            cid = md["chapter_id"]
            if cid not in chapter_map:
                chapter = md["chapter"]
                m = re.match(r"^(第[一二三四五六七八九十百零〇\d]+章)\s*(.*)$", chapter)
                chapter_map[cid] = {
                    "id": cid,
                    "number": m.group(1) if m else chapter,
                    "title": m.group(2) if m else chapter,
                    "chunk_count": 0,
                    "sections": {},
                }
            ch = chapter_map[cid]
            ch["chunk_count"] += 1
            sid = md["section_id"]
            if sid not in ch["sections"]:
                ch["sections"][sid] = {
                    "id": sid,
                    "title": md["section"],
                    "chunk_count": 0,
                }
            ch["sections"][sid]["chunk_count"] += 1
        chapters = []
        for cid in sorted(chapter_map):
            ch = chapter_map[cid]
            chapters.append(
                {
                    "id": ch["id"],
                    "number": ch["number"],
                    "title": ch["title"],
                    "chunk_count": ch["chunk_count"],
                    "sections": [ch["sections"][sid] for sid in sorted(ch["sections"])],
                }
            )
        examples: list[str] = []
        try:
            import json

            cfg = json.loads(self.settings.home_config_file.read_text(encoding="utf-8"))
            examples = [p["prompt"] for p in (cfg.get("quick_prompts") or [])]
        except Exception:
            pass
        if not examples:
            examples = [
                "张爷爷的降压药怎么吃？",
                "孩子周三有什么兴趣课？",
                "这个月还有哪些账单要交？",
                "寒假旅行计划去哪几天？",
            ]
        try:
            updated_at = datetime.fromtimestamp(
                self.settings.handbook_file.stat().st_mtime, tz=ZoneInfo(self.settings.timezone)
            ).isoformat()
        except Exception:
            updated_at = datetime.now(ZoneInfo(self.settings.timezone)).isoformat()
        return {
            "chunk_count": manifest["chunk_count"],
            "section_count": manifest["sections"],
            "chapter_count": manifest["chapters"],
            "source_chars": manifest["source_chars"],
            "chinese_chars": manifest["chinese_chars"],
            "embedding_model": self.settings.embedding_model,
            "reranker_model": self.settings.reranker_model,
            "coarse_k": self.settings.rag_coarse_k,
            "top_n": self.settings.rag_top_n,
            "chunk_size": self.settings.rag_chunk_size,
            "chunk_overlap": self.settings.rag_chunk_overlap,
            "vector_dimension": self.settings.embedding_dimension,
            "store": "PostgreSQL + pgvector",
            "updated_at": updated_at,
            "chapters": chapters,
            "examples": examples,
        }
