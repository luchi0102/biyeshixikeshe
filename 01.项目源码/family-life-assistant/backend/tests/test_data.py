"""数据与切分测试：手册体量、结构、chunk 参数与文档清洗。"""

from __future__ import annotations

import json
import re
from pathlib import Path

from conftest import PROJECT_ROOT

DATA = PROJECT_ROOT / "data"


def test_handbook_length_and_structure():
    md = (DATA / "family_handbook.md").read_text(encoding="utf-8")
    chinese = len(re.findall(r"[\u4e00-\u9fff]", md))
    assert chinese >= 8000, f"手册汉字数不足：{chinese}"
    assert len(md) >= 5000
    chapters = re.findall(r"^## (.+)$", md, re.M)
    sections = re.findall(r"^### (.+)$", md, re.M)
    assert len(chapters) == 12
    assert len(sections) == 28
    # 库外问题“我家猫叫什么名字”需无相关内容：禁词零命中
    for word in ("猫", "狗", "宠物", "名字"):
        assert word not in md, f"手册不应出现禁词：{word}"
    # 不得出现真实手机号/真实邮箱（只允许 0000 虚拟号段与 example.com）
    assert "@" in md and "example.com" in md
    phones = re.findall(r"1[3-9]\d-\d{4}-\d{4}", md)
    assert phones
    assert all("-0000-" in p for p in phones), phones


def test_structured_json_consistency():
    md = (DATA / "family_handbook.md").read_text(encoding="utf-8")
    data = json.loads((DATA / "family_handbook.json").read_text(encoding="utf-8"))
    assert data["family_name"] == "张先生一家"
    assert len(data["chapters"]) == 12
    total_sections = 0
    for ch in data["chapters"]:
        assert ch["sections"]
        for sec in ch["sections"]:
            total_sections += 1
            assert sec["id"] and sec["title"] and sec["content"]
            assert sec["content"][:24] in md, f"章节正文未出现在 md：{sec['id']}"
            assert isinstance(sec["tags"], list) and sec["tags"]
    assert total_sections == 28


def test_members_and_home_config():
    raw = json.loads((DATA / "family_members.json").read_text(encoding="utf-8"))
    members = raw["members"]
    assert [m["id"] for m in members] == ["dad", "mom", "child", "grandpa", "grandma"]
    assert all(m["email"].endswith("@example.com") for m in members)
    assert all(m["phone"].startswith("138-0000-") or "无" in m["phone"] for m in members)
    cfg = json.loads((DATA / "home_config.json").read_text(encoding="utf-8"))
    assert len(cfg["weekly_schedule"]) == 7
    assert len(cfg["quick_prompts"]) == 6
    assert len(cfg["upcoming_rules"]) == 18
    ids = {r["id"] for r in cfg["upcoming_rules"]}
    assert {"water-bill", "electricity-bill", "gas-bill", "property-parking-fee", "parent-meeting-2027"} <= ids


def test_chunking_parameters_and_metadata():
    from app.rag.ingest import SEPARATORS, build_documents

    assert "\n\n" in SEPARATORS and "\n" in SEPARATORS
    for sep in ("。", "！", "？"):
        assert sep in SEPARATORS

    # 用测试 settings（不依赖数据库），读取 .env 中 300/100
    from app.config import get_settings

    settings = get_settings()
    assert settings.rag_chunk_size == 300
    assert settings.rag_chunk_overlap == 100
    docs, manifest = build_documents(settings)
    assert manifest["chunk_count"] == len(docs) == 80
    assert manifest["chapters"] == 12 and manifest["sections"] == 28
    assert manifest["chinese_chars"] >= 8000

    ids = [d.metadata["chunk_id"] for d in docs]
    assert len(ids) == len(set(ids)), "chunk_id 应唯一"
    for d in docs:
        md = d.metadata
        assert md["chapter"].startswith("第")
        assert md["section_id"] and md["section"]
        assert md["chunk_id"].startswith(md["chapter_id"])
        assert isinstance(md["tags"], list)
        # 入库正文 = 「章节 · 小节」前缀 + splitter 切出的正文；
        # 前缀后的正文长度应不超过 chunk_size（标题前缀是额外加的检索提示）
        prefix = f"{md['chapter']} · {md['section']}\n"
        assert d.page_content.startswith(prefix)
        body = d.page_content[len(prefix) :]
        assert 0 < len(body) <= 300, f"{md['chunk_id']} 正文长度 {len(body)} > 300"
    # 至少存在一个多 chunk 的小节，证明 overlap 生效
    from collections import Counter

    counts = Counter(d.metadata["section_id"] for d in docs)
    assert max(counts.values()) >= 3
    # 相邻 chunk 有重叠文本
    by_section: dict[str, list[str]] = {}
    for d in docs:
        prefix = f"{d.metadata['chapter']} · {d.metadata['section']}\n"
        by_section.setdefault(d.metadata["section_id"], []).append(d.page_content[len(prefix) :])
    has_overlap = False
    for pieces in by_section.values():
        for a, b in zip(pieces, pieces[1:]):
            if any(a[i:] and a[i:] in b for i in range(max(0, len(a) - 120), len(a))):
                has_overlap = True
                break
    assert has_overlap, "未检测到 chunk overlap"


def test_ingest_manifest_and_jsonb(state):
    from app.db import column_data_type, table_count

    manifest = json.loads((PROJECT_ROOT / "docs/evidence/ingest_manifest.json").read_text(encoding="utf-8"))
    assert manifest["chunk_count"] == 80
    assert manifest["chunk_size"] == 300 and manifest["chunk_overlap"] == 100
    assert table_count(state.settings, state.settings.rag_table_name) == 80
    # 核心要求：langchain_metadata 由 JSON 迁移为 JSONB
    assert column_data_type(state.settings, state.settings.rag_table_name, "langchain_metadata") == "jsonb"


def test_ingest_is_idempotent_skipped(state):
    """重复执行入库脚本应跳过，不产生重复向量（用测试 settings 指向同一库）。"""
    from app.rag.ingest import ingest_handbook

    # 传入已加载 embeddings 会触发模型；这里直接检查跳过逻辑前先 fast-path：
    # 当前表已有 80 条，ingest_handbook 在加载模型前即会返回 skipped。
    result = ingest_handbook(state.settings, reset=False)
    assert result.status == "skipped"
    assert result.chunk_count == 80
