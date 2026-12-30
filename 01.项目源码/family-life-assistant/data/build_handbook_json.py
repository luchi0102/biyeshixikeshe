#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 family_handbook.md 生成 family_handbook.json（结构化索引）。

md 是主要可读原文；本脚本只做“标题 / 正文 / 标签”的机械拆分，
不改写任何正文。标签表按小节 id 维护在本文件 TAGS 中。
运行：python build_handbook_json.py
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
MD_PATH = BASE_DIR / "family_handbook.md"
OUT_PATH = BASE_DIR / "family_handbook.json"

FAMILY_NAME = "张先生一家"
VERSION = "1.0.0"
SOURCE = "family_handbook.md"
DISCLAIMER = (
    "本手册为虚构演示资料，不构成医疗建议，仅作为家庭内部提醒；"
    "所有人物、电话、邮箱、地址、医疗与订单信息均为虚构，仅用于课程设计演示。"
)

CHINESE_NUMERALS = [
    "第一章", "第二章", "第三章", "第四章", "第五章", "第六章",
    "第七章", "第八章", "第九章", "第十章", "第十一章", "第十二章",
]

CHAPTER_RE = re.compile(r"^## (第[一二三四五六七八九十]+章) (.+?)\s*$")
SECTION_RE = re.compile(r"^### (\d+)\.(\d+) (.+?)\s*$")
H1_RE = re.compile(r"^# (.+?)\s*$")
ANY_HEADING_RE = re.compile(r"^#{1,6}\s")

# 每个小节 2–6 个检索关键词（用于向量检索 / 重排的元数据与标签展示）。
TAGS = {
    "1.1": ["家庭成员", "通讯录", "出生日期", "职业", "联系电话"],
    "1.2": ["成员偏好", "饮食口味", "过敏", "晨跑", "烘焙"],
    "1.3": ["亲属联络", "纪念日", "生日", "家庭住址", "物业", "社区"],
    "2.1": ["家庭药箱", "用药原则", "就医", "医保", "年度体检"],
    "2.2": ["降压药", "苯磺酸氨氯地平片", "高血压", "漏服", "血压监测", "复诊"],
    "2.3": ["二甲双胍片", "糖尿病", "低血糖", "血糖监测", "青霉素过敏"],
    "2.4": ["花粉过敏", "氯雷他定片", "生理盐水洗鼻", "春季防护"],
    "2.5": ["退烧药", "布洛芬混悬液", "芒果过敏", "儿童用药", "发热护理"],
    "3.1": ["缴费日历", "水费", "电费", "燃气费", "物业费"],
    "3.2": ["电费户号", "水费", "燃气费", "物业费", "车位管理费", "缴费方式"],
    "3.3": ["月度预算", "应急金", "教育金", "记账"],
    "4.1": ["家电保修", "冰箱", "洗衣机", "空调", "售后电话", "品牌型号"],
    "4.2": ["报修流程", "家电保养", "售后电话", "滤芯更换", "过保维修"],
    "5.1": ["实验小学", "三年级二班", "接送安排", "放学时间", "校服"],
    "5.2": ["钢琴课", "博雅琴行", "校园足球", "作业安排", "家长会", "寒假"],
    "6.1": ["西双版纳", "寒假旅行", "航班", "酒店", "行程"],
    "6.2": ["旅行预算", "旅游意外险", "景区门票", "包车", "行前待办"],
    "6.3": ["旅行行李", "旅行药品", "注意事项", "过敏", "防晒"],
    "7.1": ["番茄牛腩", "家常菜谱", "小雨最爱", "少辣", "做法"],
    "7.2": ["清蒸鲈鱼", "香菇鸡汤", "虾仁蒸蛋", "少盐", "家常菜谱"],
    "7.3": ["蒜蓉西兰花", "小米南瓜粥", "一周菜单", "早餐", "减脂餐"],
    "8.1": ["家务分工", "做饭", "倒垃圾", "家庭阅读", "晚餐时间"],
    "8.2": ["家庭会议", "家庭日", "垃圾分类", "快递", "出门检查", "门禁"],
    "9.1": ["燃气泄漏", "燃气抢修", "火情", "用电安全", "灭火器"],
    "9.2": ["老人跌倒", "海姆立克", "紧急电话", "应急包", "极端天气"],
    "10.1": ["家庭WiFi", "ShiguangHome", "访客网络", "宽带", "智能音箱", "网络报修"],
    "11.1": ["重要资料", "保险柜", "密码管理", "备份", "家庭邮箱"],
    "12.1": ["家庭活动", "家庭日", "年度关键词", "2027目标", "近郊徒步", "家庭旅行"],
}


def parse_markdown(text: str):
    """把手册 md 拆成章节与小节；返回 (chapters, intro_han_lines)。"""
    if text.startswith("\ufeff"):
        text = text.lstrip("\ufeff")
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")

    chapters = []
    chapter = None
    section = None
    section_lines = []
    h1_seen = False
    intro_lines = []

    def flush_section():
        nonlocal section, section_lines
        if section is not None:
            content = "\n".join(section_lines).strip()
            section["content"] = content
            chapter["sections"].append(section)
            section = None
            section_lines = []

    for raw in lines:
        m_ch = CHAPTER_RE.match(raw)
        if m_ch:
            flush_section()
            chapter = {"number": m_ch.group(1), "title": m_ch.group(2).strip(), "sections": []}
            chapters.append(chapter)
            continue
        m_sec = SECTION_RE.match(raw)
        if m_sec:
            if chapter is None:
                raise ValueError(f"小节出现在章之前：{raw}")
            flush_section()
            sec_id = f"{m_sec.group(1)}.{m_sec.group(2)}"
            section = {"id": sec_id, "title": m_sec.group(3).strip()}
            section_lines = []
            continue
        if ANY_HEADING_RE.match(raw):
            if H1_RE.match(raw):
                if h1_seen or chapters:
                    raise ValueError(f"意外的 H1 标题：{raw}")
                h1_seen = True
                intro_lines.append(raw)
                continue
            raise ValueError(f"无法识别的标题层级：{raw}")
        if section is not None:
            section_lines.append(raw)
        elif chapter is not None:
            # 章标题与第一个小节之间不放正文（保持 md 与 JSON 一一对应）。
            if raw.strip():
                raise ValueError(f"章与节之间存在未归属正文：{raw[:40]}")
        else:
            intro_lines.append(raw)

    flush_section()
    if not h1_seen:
        raise ValueError("缺少 H1 总标题")
    if len(chapters) != len(CHINESE_NUMERALS):
        raise ValueError(f"章数应为 {len(CHINESE_NUMERALS)}，实际 {len(chapters)}")

    expected_section = 1
    for ci, ch in enumerate(chapters, 1):
        if ch["number"] != CHINESE_NUMERALS[ci - 1]:
            raise ValueError(f"第 {ci} 章编号不符：{ch['number']}")
        if not ch["sections"]:
            raise ValueError(f"{ch['number']} 没有小节")
        for si, sec in enumerate(ch["sections"], 1):
            if sec["id"] != f"{ci}.{si}":
                raise ValueError(f"小节编号不连续：期望 {ci}.{si}，实际 {sec['id']}")
            if not sec.get("content"):
                raise ValueError(f"小节 {sec['id']} 正文为空")
            expected_section += 1

    return chapters, intro_lines


def main() -> int:
    text = MD_PATH.read_text(encoding="utf-8")
    chapters, _intro = parse_markdown(text)

    total_sections = 0
    for ci, ch in enumerate(chapters, 1):
        out_sections = []
        for sec in ch["sections"]:
            sid = sec["id"]
            tags = TAGS.get(sid)
            if tags is None:
                raise ValueError(f"缺少 {sid} 的标签配置")
            if not (2 <= len(tags) <= 6):
                raise ValueError(f"{sid} 标签数应为 2–6，实际 {len(tags)}")
            out_sections.append(
                {"id": sid, "title": sec["title"], "content": sec["content"], "tags": list(tags)}
            )
            total_sections += 1
        ch["sections"] = out_sections
        ch["id"] = f"ch-{ci:02d}"

    # 去掉解析阶段的临时键，按契约顺序输出：id, number, title, sections。
    out_chapters = [
        {"id": ch["id"], "number": ch["number"], "title": ch["title"], "sections": ch["sections"]}
        for ch in chapters
    ]
    extra_keys = set(TAGS) - {s["id"] for ch in out_chapters for s in ch["sections"]}
    if extra_keys:
        raise ValueError(f"TAGS 中存在多余的小节 id：{sorted(extra_keys)}")

    payload = {
        "family_name": FAMILY_NAME,
        "version": VERSION,
        "source": SOURCE,
        "disclaimer": DISCLAIMER,
        "chapters": out_chapters,
    }
    OUT_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(
        f"[build] 已生成 {OUT_PATH.name}：{len(out_chapters)} 章 / {total_sections} 节，"
        f"{OUT_PATH.stat().st_size} bytes"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
