"""家庭资料库入库：TextLoader → 清洗 → 按节 RecursiveCharacterTextSplitter → 向量化 → pgvector。

参数遵循课程要求：chunk_size=300、chunk_overlap=100，separators 含段落、行、句号、
感叹号、问号；并用 langchain_metadata 保存章节、小节、标签等结构化元数据。
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from langchain_community.document_loaders import TextLoader
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.config import Settings
from app.db import db_reachable, table_count, table_exists
from app.rag.embeddings import LazyHuggingFaceEmbeddings
from app.rag.vector_store import RAGVectorStoreManager

logger = logging.getLogger(__name__)

SEPARATORS = ["\n\n", "\n", "。", "！", "？", "；", "，", " ", ""]
PREFIX_TEMPLATE = "{chapter} · {section}"
EMBED_DIM = 768


@dataclass
class IngestResult:
    status: str
    chunk_count: int
    sections: int
    chapters: int
    source_chars: int
    chinese_chars: int
    table: str
    message: str
    samples: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


def clean_markdown(text: str) -> str:
    """文档清洗：统一换行、去 BOM、规范空白，保留 Markdown 结构与表格。"""
    text = (text or "").replace("\ufeff", "").replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in text.split("\n")]
    cleaned = "\n".join(lines)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip() + "\n"


def _chapter_id(number_text: str, index: int) -> str:
    # “第一章” → ch-01
    m = re.search(r"(\d+)", number_text)
    if m:
        return f"ch-{int(m.group(1)):02d}"
    return f"ch-{index:02d}"


def parse_sections(markdown: str, tags_by_section: dict[str, list[str]] | None = None) -> list[dict[str, Any]]:
    """把清洗后的 Markdown 解析为 (章、节) 结构；正文完全来自 TextLoader 加载的文本。"""
    tags = tags_by_section or {}
    sections: list[dict[str, Any]] = []
    chapter = ""
    chapter_id = ""
    current: dict[str, Any] | None = None
    buf: list[str] = []

    def flush() -> None:
        nonlocal current, buf
        if current is not None:
            body = "\n".join(buf).strip()
            if body:
                current["content"] = body
                current["tags"] = tags.get(current["section_id"], current.get("tags") or [])
                sections.append(current)
        current = None
        buf = []

    for line in markdown.split("\n"):
        if line.startswith("## "):
            flush()
            chapter = line[3:].strip()
            number = chapter.split(" ", 1)[0]
            chapter_id = _chapter_id(number, len({s["chapter_id"] for s in sections}) + 1)
            current = None
        elif line.startswith("### "):
            flush()
            title = line[4:].strip()
            sid = title.split(" ", 1)[0]
            sec_title = title[len(sid) :].strip() if title.startswith(sid) else title
            current = {
                "chapter_id": chapter_id,
                "chapter": chapter,
                "section_id": sid,
                "section": sec_title,
                "title": sec_title,
            }
        elif current is not None:
            buf.append(line)
    flush()
    return sections


def _load_section_tags(settings: Settings) -> dict[str, list[str]]:
    path = settings.handbook_json_file
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        out: dict[str, list[str]] = {}
        for ch in data.get("chapters", []):
            for sec in ch.get("sections", []):
                sid = str(sec.get("id") or "").strip()
                if sid:
                    out[sid] = list(sec.get("tags") or [])
        return out
    except Exception as exc:  # noqa: BLE001
        logger.warning("读取结构化标签失败，将忽略 tags：%s", exc)
        return {}


def make_splitter(settings: Settings) -> RecursiveCharacterTextSplitter:
    return RecursiveCharacterTextSplitter(
        chunk_size=settings.rag_chunk_size,
        chunk_overlap=settings.rag_chunk_overlap,
        separators=SEPARATORS,
        length_function=len,
        add_start_index=False,
    )


def build_documents(settings: Settings) -> tuple[list[Document], dict[str, Any]]:
    """读取并用 TextLoader + RecursiveCharacterTextSplitter 生成切片。"""
    path = settings.handbook_file
    if not path.exists():
        raise FileNotFoundError(f"家庭手册不存在：{path}")
    loader = TextLoader(str(path), encoding="utf-8")
    loaded = loader.load()
    if not loaded:
        raise ValueError("家庭手册为空，TextLoader 未加载到内容")
    raw_text = "\n".join(doc.page_content for doc in loaded)
    cleaned = clean_markdown(raw_text)
    tags = _load_section_tags(settings)
    sections = parse_sections(cleaned, tags)
    if not sections:
        raise ValueError("未能从手册中解析出章节，请检查 Markdown 标题层级（## 章 / ### 节）")

    splitter = make_splitter(settings)
    documents: list[Document] = []
    stats_sections: list[dict[str, Any]] = []
    for sec in sections:
        body = sec["content"]
        pieces = splitter.split_text(body)
        prefix = PREFIX_TEMPLATE.format(chapter=sec["chapter"], section=sec["section"])
        sec_count = 0
        for i, piece in enumerate(pieces, 1):
            piece = piece.strip()
            if not piece:
                continue
            chunk_id = f"{sec['chapter_id']}-{sec['section_id']}-{i:02d}"
            # 标题拼在每个 chunk 前，避免后段切片丢失主题；正文仍由 splitter 按 300/100 切分
            page_content = f"{prefix}\n{piece}"
            metadata = {
                "chunk_id": chunk_id,
                "chapter_id": sec["chapter_id"],
                "chapter": sec["chapter"],
                "section_id": sec["section_id"],
                "section": sec["section"],
                "title": sec["title"],
                "tags": sec["tags"],
                "source": path.name,
                "chunk_index": i,
            }
            documents.append(Document(page_content=page_content, metadata=metadata))
            sec_count += 1
        stats_sections.append(
            {
                "chapter_id": sec["chapter_id"],
                "chapter": sec["chapter"],
                "section_id": sec["section_id"],
                "section": sec["section"],
                "chunk_count": sec_count,
            }
        )

    chinese_chars = len(re.findall(r"[\u4e00-\u9fff]", raw_text))
    manifest = {
        "source": str(path.name),
        "source_chars": len(raw_text),
        "chinese_chars": chinese_chars,
        "chapters": len({s["chapter_id"] for s in sections}),
        "sections": len(sections),
        "chunk_count": len(documents),
        "chunk_size": settings.rag_chunk_size,
        "chunk_overlap": settings.rag_chunk_overlap,
        "separators": SEPARATORS,
        "prefix_template": PREFIX_TEMPLATE,
        "sections_meta": stats_sections,
    }
    return documents, manifest


def _write_manifest(settings: Settings, result: IngestResult) -> None:
    out = settings.resolve("docs/evidence/ingest_manifest.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = result.as_dict()
    payload.update(
        {
            "source": "family_handbook.md",
            "chunk_size": settings.rag_chunk_size,
            "chunk_overlap": settings.rag_chunk_overlap,
            "separators": SEPARATORS,
            "embedding_model": settings.embedding_model,
            "reranker_model": settings.reranker_model,
            "coarse_k": settings.rag_coarse_k,
            "top_n": settings.rag_top_n,
            "vector_dimension": settings.embedding_dimension,
            "metadata_type": "jsonb",
        }
    )
    payload["generated_at"] = datetime.now(ZoneInfo(settings.timezone)).isoformat()
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def ingest_handbook(
    settings: Settings,
    *,
    reset: bool = False,
    embeddings: LazyHuggingFaceEmbeddings | None = None,
) -> IngestResult:
    """向量化并写入 pgvector。重复执行默认跳过；只有 reset=True 才清空旧数据重入。"""
    if not db_reachable(settings):
        raise RuntimeError("无法连接 PostgreSQL，请先启动数据库并运行 init_database.py")
    if not table_exists(settings, settings.rag_table_name):
        raise RuntimeError("向量表不存在，请先运行 `python backend/scripts/init_database.py`。")
    existing = table_count(settings, settings.rag_table_name)
    documents, manifest = build_documents(settings)
    if existing > 0 and not reset:
        result = IngestResult(
            status="skipped",
            chunk_count=existing,
            sections=manifest["sections"],
            chapters=manifest["chapters"],
            source_chars=manifest["source_chars"],
            chinese_chars=manifest["chinese_chars"],
            table=settings.rag_table_name,
            message=(
                f"向量表已有 {existing} 条切片；为避免重复入库已跳过。"
                "如需重建，请显式运行 ingest_handbook.py --reset（会先清空旧向量）。"
            ),
            samples=[],
        )
        _write_manifest(settings, result)
        return result

    if reset and existing > 0:
        from psycopg import sql

        from app.db import connect

        with connect(settings) as conn:
            conn.execute(sql.SQL("TRUNCATE TABLE {}").format(sql.Identifier(settings.rag_table_name)))
        logger.info("已清空旧向量 %s 条，准备重新入库", existing)

    emb = embeddings or LazyHuggingFaceEmbeddings(settings)
    manager = RAGVectorStoreManager(settings, emb)
    logger.info("开始向量化 %s 个切片（模型 %s）...", len(documents), settings.effective_embedding_model)
    manager.add_documents(documents)
    final_count = table_count(settings, settings.rag_table_name)
    samples = [
        {"chunk_id": d.metadata["chunk_id"], "section": d.metadata["section"], "preview": d.page_content[:80]}
        for d in documents[:5]
    ]
    result = IngestResult(
        status="ingested",
        chunk_count=final_count,
        sections=manifest["sections"],
        chapters=manifest["chapters"],
        source_chars=manifest["source_chars"],
        chinese_chars=manifest["chinese_chars"],
        table=settings.rag_table_name,
        message=f"入库完成：{manifest['sections']} 节，{final_count} 个切片（chunk_size=300 / overlap=100）。",
        samples=samples,
    )
    _write_manifest(settings, result)
    return result
