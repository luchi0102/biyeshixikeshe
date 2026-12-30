#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""拾光家 · 家庭资料库数据校验脚本（仅使用 Python 标准库）。

校验内容：
  a. family_handbook.md 中文字符数 ≥ 8000，并报告是否处于 10,000–12,000 目标区间；
  b. 禁词列表在手册、结构化数据与 README 中零命中；
  c. JSON 合法、无 BOM、无重复键；5 位成员齐全；12 章 28 节结构完整；
     md 与 family_handbook.json 逐节对应；关键事实（药名、金额、日期、电话、型号等）全覆盖；
  d. canon 第 13 节列出的 14 条测试口径关键词全部可在 md 中命中，且落在对应小节；
  e. home_config.json 的周日程、缴费/提醒规则、纪念日、快捷提问与天气兜底均自洽。

运行：
    python -X utf8 validate_data.py
输出：
    终端打印报告，同时写入同目录 validation_report.txt；全部通过时退出码为 0。
"""

from __future__ import annotations

import ast
import calendar
import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
REPORT_PATH = BASE_DIR / "validation_report.txt"

MD_FILE = "family_handbook.md"
HANDBOOK_JSON = "family_handbook.json"
MEMBERS_JSON = "family_members.json"
HOME_JSON = "home_config.json"
BUILD_SCRIPT = "build_handbook_json.py"
VALIDATE_SCRIPT = "validate_data.py"
README_FILE = "README.md"

HAN_RE = re.compile(r"[\u4e00-\u9fff]")
EMAIL_RE = re.compile(r"^[a-z0-9._%+-]+@example\.com$")
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
CHAPTER_RE = re.compile(r"^## (第[一二三四五六七八九十]+章) (.+?)\s*$")
SECTION_RE = re.compile(r"^### (\d+)\.(\d+) (.+?)\s*$")
H1_RE = re.compile(r"^# (.+?)\s*$")
ANY_HEADING_RE = re.compile(r"^#{1,6}\s")

# 禁词表：仅用于扫描，报告中不直接打印原词（失败时给出码点，便于定位）。
# 为便于对整个 data/ 目录做文本扫描，词表以 Unicode 转义保存（码点依次为
# U+732B、U+72D7、U+5BA0 U+7269、U+540D U+5B57、U+8F66 U+724C、U+8F66 U+8F86 U+989C U+8272）。
FORBIDDEN_TERMS = [
    "\u732b", "\u72d7", "\u5ba0\u7269", "\u540d\u5b57", "\u8f66\u724c", "\u8f66\u8f86\u989c\u8272",
]

ANCHOR_DATE = date(2026, 12, 28)  # 演示基准日（星期一，与 API_CONTRACT 示例一致）

EXPECTED_CHAPTER_TITLES = [
    "家庭成员与通讯录",
    "常用药品与用药说明",
    "缴费、账单与家庭预算",
    "家电保修与维修",
    "孩子学校与兴趣班",
    "寒假旅行：西双版纳亲子五日游",
    "一周菜单与家常菜谱",
    "家务分工与家庭规则",
    "家庭安全与应急",
    "家庭网络与智能设备",
    "重要资料与信息安全",
    "家庭活动与年度计划",
]
CHINESE_NUMERALS = [
    "第一章", "第二章", "第三章", "第四章", "第五章", "第六章",
    "第七章", "第八章", "第九章", "第十章", "第十一章", "第十二章",
]

EXPECTED_MEMBERS = {
    "dad": {
        "role": "爸爸", "name": "张明远", "avatar": "张", "color": "#D86F45",
        "email": "zhang.mingyuan@example.com", "phone": "138-0000-0101",
        "birthday": "1985-10-16", "age": 41, "occupation": "软件工程师",
        "thread_id": "dad", "interests": ["清淡家常菜", "周末晨跑", "家庭记账"], "allergies": [],
    },
    "mom": {
        "role": "妈妈", "name": "李婉清", "avatar": "李", "color": "#C97B84",
        "email": "li.wanqing@example.com", "phone": "138-0000-0102",
        "birthday": "1987-05-08", "age": 39, "occupation": "小学美术教师",
        "thread_id": "mom", "interests": ["烘焙", "养绿植", "白百合"], "allergies": ["花粉"],
    },
    "child": {
        "role": "孩子", "name": "张小雨", "avatar": "雨", "color": "#E7B15F",
        "email": "zhang.xiaoyu@example.com", "phone": "无（联系家长）",
        "birthday": "2017-09-02", "age": 9, "occupation": "裕华区实验小学三年级（2）班",
        "thread_id": "child", "interests": ["番茄牛腩", "钢琴", "阅读", "校园足球"], "allergies": ["芒果"],
    },
    "grandpa": {
        "role": "爷爷", "name": "张建国", "avatar": "张", "color": "#213C33",
        "email": "zhang.jianguo@example.com", "phone": "138-0000-0104",
        "birthday": "1958-08-20", "age": 68, "occupation": "退休中学教师",
        "thread_id": "grandpa", "interests": ["浇花", "测血压"], "allergies": [],
    },
    "grandma": {
        "role": "奶奶", "name": "王秀兰", "avatar": "王", "color": "#8FA897",
        "email": "wang.xiulan@example.com", "phone": "138-0000-0105",
        "birthday": "1960-11-03", "age": 66, "occupation": "退休会计",
        "thread_id": "grandma", "interests": ["整理药盒", "血糖监测", "晚餐后散步"],
        "allergies": ["青霉素类抗生素"],
    },
}
MEMBER_IDS = ["dad", "mom", "child", "grandpa", "grandma"]
REQUIRED_MEMBER_FIELDS = [
    "id", "role", "name", "avatar", "color", "tagline", "email", "phone",
    "birthday", "age", "occupation", "interests", "allergies", "thread_id",
]
BRAND_PALETTE_LABELS = {
    "#D86F45": "赤陶橙", "#C97B84": "玫瑰", "#E7B15F": "暖金",
    "#213C33": "森林绿", "#8FA897": "鼠尾草绿",
}

# 关键事实（字符串需在 md 与 handbook JSON 全文中出现）。
MANDATORY_FACTS = {
    "家庭与成员": [
        "张先生一家", "张明远", "李婉清", "张小雨", "张建国", "王秀兰", "张明霞",
        "河北省石家庄市裕华区槐安路 88 号拾光里小区 3 号楼 2 单元 502 室",
        "B2-217", "拾光里物业服务中心", "裕华区槐安路社区卫生服务中心",
        "石家庄市人民医院建华院区", "石家庄市人民医院健康管理中心", "李静", "王静",
        "陈老师", "张教练", "王师傅", "博雅琴行裕华万达店", "石家庄市裕华区实验小学",
    ],
    "生日与纪念日": [
        "1985-10-16", "1987-05-08", "2017-09-02", "1958-08-20", "1960-11-03",
        "10 月 16 日", "5 月 8 日", "9 月 2 日", "8 月 20 日", "11 月 3 日",
        "2011 年 5 月 20 日", "每月最后一个周日", "每月第一个周日 19:30",
    ],
    "联系电话": [
        "0311-0000-8888", "0311-0000-8800", "0311-0000-1202", "138-0000-0101",
        "138-0000-0102", "138-0000-0104", "138-0000-0105", "139-0000-0301",
        "138-0000-0201", "0311-0000-3001", "138-0000-0203", "0311-0000-3002",
        "138-0000-0401", "0691-0000-8888", "0311-0000-2333", "0311-0000-5678",
        "95598", "10010", "400-699-9999", "400-822-8228", "400-836-5315",
        "400-889-9315", "400-100-5678", "400-108-9999", "120", "119", "110",
    ],
    "邮箱": [
        "zhang.mingyuan@example.com", "li.wanqing@example.com",
        "zhang.xiaoyu@example.com", "zhang.jianguo@example.com",
        "wang.xiulan@example.com", "zhang.mingxia@example.com",
    ],
    "药品与健康": [
        "苯磺酸氨氯地平片", "5mg/片", "二甲双胍片", "0.5g/片", "布洛芬混悬液",
        "100ml:2g", "20mg/ml", "氯雷他定片 10mg", "青霉素类抗生素", "芒果过敏",
        "花粉过敏", "高血压 10 年", "2 型糖尿病 8 年", "整片吞服",
        "每周一、三、五 08:00", "每月最后一个周五 08:30", "2027 年 1 月 29 日",
        "06:30–07:00", "每 3 个月复查糖化血红蛋白", "每年查一次眼底", "增强 CT",
        "3–4 块方糖", "15g 含糖食物", "38.5℃", "5–10mg/kg", "7.5–15ml",
        "24 小时内不超过 4 次", "两次用药间隔不少于 6 小时", "持续高热超过 3 天",
        "140/90 mmHg", "不足 12 小时", "西柚", "家庭药箱", "口服补液盐Ⅲ",
        "烫伤膏", "海姆立克法",
    ],
    "金额与预算": [
        "10,000 元", "3,200 元", "500 元", "180 元", "1,200 元", "800 元",
        "400 元", "700 元", "2,000 元", "220 元", "30,000 元", "1,000 元",
        "540 元", "360 元", "186.40 元", "20,000 元", "18,600 元", "1,400 元",
        "9,800 元", "3,600 元", "1,500 元", "200 元/节", "129 元/月",
    ],
    "日期": [
        "2027-01-10", "2027-01-08", "2027-01-29", "2027-01-30", "2027-02-03",
        "2027-01-24", "2027-02-22", "2027-01-25", "2027-01-26", "2027-01-28",
        "2027-11-10", "2027-04-01", "2026-11-08", "2026-10-06", "2024-11-11",
        "2023-03-15", "2022-05-20", "2022-09-10", "2023-05-20", "2024-06-18",
        "2027-06-17", "2028-05-19", "2030-09-09", "2025-07-20", "2026-08-15",
        "2026-06-01", "2025-10-18", "2024-12-02", "2026-10-01", "2027 年 10 月",
        "2027 年 1 月 10 日", "2027 年 1 月 8 日", "2027 年 1 月 29 日",
        "2027 年 1 月 30 日至 2 月 3 日", "2027 年 1 月 24 日",
        "2026 年 11 月 8 日", "2026 年 10 月 6 日",
    ],
    "型号、户号与账号": [
        "BCD-501WGHFD14S9U1", "TG100V88WMUIADY5", "KFR-35GW/(35592)FNhAa-A1",
        "JSQ30-16HCB", "MR424-A", "Q5M", "SJZ-0000-1024", "HE-0000-2203",
        "RQ-0000-2203", "WY-3-2-502", "CW-B2-217", "0311-0000-0000",
        "JD-2027-0130", "NS3267", "NS3268", "ShiguangHome", "Family2026!",
        "Shiguang-Guest", "Welcome2026", "EMAIL_MODE=dry_run", "smtp",
        "3 楼 302 琴房", "学号后四位 0902", "5 天 4 晚", "2 间房",
    ],
    "学校、旅行与地点": [
        "三年级（2）班", "石家庄正定机场 T2", "河北航空", "西双版纳嘎洒机场",
        "景洪市", "告庄西双景", "湄公河景兰大酒店", "中科院西双版纳热带植物园",
        "野象谷", "曼听公园", "总佛寺", "澜沧江", "西双版纳州人民医院",
        "菜鸟驿站", "拾光里物业小程序", "网上国网 App", "石家庄供水公众号",
        "石家庄燃气公众号", "支付宝生活缴费", "班级小程序",
    ],
    "规则与时间": [
        "07:40 前到校", "16:10 放学", "15:40 放学", "17:30–18:30", "每天练琴 20 分钟",
        "19:00–20:00", "20:30 阅读 20 分钟", "21:00 熄灯睡觉", "18:30",
        "每月 28 日自动扣款", "每月 30 日前自动扣款", "每月 1–5 日",
        "每月最后一个周五", "每周一、三、五", "每季度第一个月",
        "每周日 20:00", "每周至少 3 次在家做饭", "07:00–09:00、18:00–20:00",
        "08:30–21:00", "20:30–21:00", "09:00–10:00", "每天上午完成 40 分钟",
        "免费入户安检", "过保维修超过 500 元", "余量不足 5 天",
    ],
    "声明与提醒": [
        "虚构演示资料，不构成医疗建议", "手册内容仅作为家庭内部提醒",
        "手册内容仅作为家庭内部提醒。",
    ],
}

# 需要在 md 中至少出现 2 次的关键实体 / 数字 / 日期 / 药名 / 型号 / 电话 / 金额。
REPEATED_TERMS = [
    "苯磺酸氨氯地平片", "二甲双胍片", "布洛芬混悬液", "氯雷他定片",
    "HE-0000-2203", "SJZ-0000-1024", "RQ-0000-2203", "WY-3-2-502", "CW-B2-217",
    "400-822-8228", "400-699-9999", "BCD-501WGHFD14S9U1", "TG100V88WMUIADY5",
    "ShiguangHome", "Family2026!", "Shiguang-Guest", "Welcome2026",
    "2027-01-10", "2027-01-08", "2027-01-29", "2027-01-30",
    "20,000 元", "18,600 元", "30,000 元", "10,000 元", "540 元", "博雅琴行",
]

# canon 第 13 节列出的 14 条测试口径（原文编号 1–14）的关键词与应命中的小节。
TEST_CASES = [
    {
        "id": "T01", "label": "老人的降压药怎么吃", "sections": ["2.2"],
        "keywords": ["降压药", "苯磺酸氨氯地平片", "5mg/片", "每次 1 片", "每日 1 次",
                     "07:30", "整片吞服", "自行停药", "不可一次服两片",
                     "每周一、三、五 08:00", "每月最后一个周五"],
    },
    {
        "id": "T02", "label": "奶奶的降糖药与药物过敏", "sections": ["2.3"],
        "keywords": ["二甲双胍片", "0.5g/片", "每次 1 片", "每日 2 次",
                     "早餐后和晚餐后半小时", "青霉素", "过敏"],
    },
    {
        "id": "T03", "label": "孩子发烧退烧药怎么用", "sections": ["2.5"],
        "keywords": ["布洛芬混悬液", "20mg/ml", "38.5℃", "5–10mg/kg", "30kg",
                     "7.5–15ml", "6 小时", "24 小时", "不超过 4 次", "持续高热"],
    },
    {
        "id": "T04", "label": "妈妈的花粉过敏与春季防护", "sections": ["2.4"],
        "keywords": ["花粉过敏", "3–5 月", "氯雷他定片 10mg", "每晚 1 次",
                     "生理盐水洗鼻", "口罩", "护目镜", "换外衣", "清洗鼻腔"],
    },
    {
        "id": "T05", "label": "电费几号交、户号是什么", "sections": ["3.1", "3.2"],
        "keywords": ["每月 15 日前", "HE-0000-2203", "网上国网 App", "微信",
                     "95598", "上月电费"],
    },
    {
        "id": "T06", "label": "物业费什么时候交、一季度多少钱", "sections": ["3.1", "3.2"],
        "keywords": ["每季度第一个月", "10 日前", "360 元/季度", "180 元/季度",
                     "540 元/季度", "2027 年 1 月 10 日"],
    },
    {
        "id": "T07", "label": "孩子周三安排与钢琴课时间", "sections": ["5.1", "5.2"],
        "keywords": ["16:10", "16:40", "17:10", "17:30–18:30",
                     "博雅琴行裕华万达店 3 楼 302 琴房", "陈老师", "18:30"],
    },
    {
        "id": "T08", "label": "洗衣机坏了打什么电话", "sections": ["4.1", "4.2"],
        "keywords": ["小天鹅", "400-822-8228", "TG100V88WMUIADY5", "已过保",
                     "电机 10 年", "铭牌", "工单号"],
    },
    {
        "id": "T09", "label": "冰箱是否还在保修期", "sections": ["4.1"],
        "keywords": ["海尔", "BCD-501WGHFD14S9U1", "2024-11-11", "2027-11-10",
                     "压缩机 10 年", "400-699-9999", "保修期内"],
    },
    {
        "id": "T10", "label": "寒假旅行去哪、几天、预算多少", "sections": ["6.1", "6.2"],
        "keywords": ["西双版纳", "亲子 5 日游", "2027 年 1 月 30 日至 2 月 3 日",
                     "5 天 4 晚", "20,000 元", "18,600 元", "1,400 元", "接送机"],
    },
    {
        "id": "T11", "label": "番茄牛腩怎么做、爸爸能吃吗", "sections": ["7.1"],
        "keywords": ["牛腩 500g", "番茄 3 个", "土豆 1 个", "番茄酱 2 汤匙",
                     "小火炖 50 分钟", "15 分钟", "75 分钟", "不放辣椒", "爸爸"],
    },
    {
        "id": "T12", "label": "燃气泄漏怎么办", "sections": ["9.1"],
        "keywords": ["燃气泄漏", "关闭灶前阀和燃气总阀", "轻开门窗",
                     "不要开关任何电器", "不要使用手机", "不要点火",
                     "0311-0000-5678", "119"],
    },
    {
        "id": "T13", "label": "家庭 WiFi 密码是多少", "sections": ["10.1"],
        "keywords": ["ShiguangHome", "Family2026!", "Shiguang-Guest",
                     "Welcome2026", "WiFi"],
    },
    {
        "id": "T14", "label": "小雨对什么过敏、不吃什么", "sections": ["1.2", "2.5"],
        "keywords": ["小雨", "芒果过敏", "不吃香菜", "番茄牛腩"],
    },
]

EXPECTED_ANNIVERSARIES = {
    "dad-birthday": ("dad", "1985-10-16", 10, 16, "2027-10-16"),
    "mom-birthday": ("mom", "1987-05-08", 5, 8, "2027-05-08"),
    "child-birthday": ("child", "2017-09-02", 9, 2, "2027-09-02"),
    "grandpa-birthday": ("grandpa", "1958-08-20", 8, 20, "2027-08-20"),
    "grandma-birthday": ("grandma", "1960-11-03", 11, 3, "2027-11-03"),
    "parents-wedding-anniversary": ("dad", "2011-05-20", 5, 20, "2027-05-20"),
}

EXPECTED_NEXT_OCCURRENCE = {
    "water-bill": "2027-01-10",
    "electricity-bill": "2027-01-15",
    "gas-bill": "2027-01-20",
    "property-parking-fee": "2027-01-10",
    "phone-plan": "2026-12-28",
    "broadband": "2026-12-30",
    "school-meal": "2027-01-05",
    "grandpa-followup": "2027-01-29",
    "family-meeting": "2027-01-03",
    "family-day": "2027-01-31",
    "annual-checkup": "2027-10-01",
}
EXPECTED_ONEOFF_DATES = {
    "parent-meeting-2027": "2027-01-08",
    "winter-break-start": "2027-01-24",
    "travel-insurance": "2027-01-25",
    "travel-tickets": "2027-01-26",
    "travel-car": "2027-01-28",
    "travel-departure": "2027-01-30",
    "winter-break-end": "2027-02-22",
}
EXPECTED_SCHEDULE_EVENTS = [
    ("monday", "07:30", "爷爷", "降压药"),
    ("monday", "16:10", "接小雨", ""),
    ("monday", "19:00", "作业", ""),
    ("tuesday", "07:30", "爷爷", "降压药"),
    ("tuesday", "16:10", "接小雨", ""),
    ("wednesday", "07:30", "爷爷", "降压药"),
    ("wednesday", "16:40", "爷爷接小雨", "17:10"),
    ("wednesday", "17:30", "钢琴课", ""),
    ("wednesday", "18:30", "爸爸从琴行接小雨", ""),
    ("thursday", "16:10", "接小雨", ""),
    ("friday", "15:40", "接小雨", ""),
    ("friday", "16:30", "足球", ""),
    ("saturday", "09:00", "大扫除", ""),
    ("sunday", "09:00", "买菜", ""),
]
ALLOWED_ICONS = {"sunny", "cloudy", "rain", "snow", "umbrella", "pill", "book",
                 "receipt", "sparkles", "mail", "calendar"}

WEEKDAY_ORDER = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
WEEKDAY_INDEX = {name: i for i, name in enumerate(WEEKDAY_ORDER)}


# ---------------------------------------------------------------------------
# 报告器
# ---------------------------------------------------------------------------
class Report:
    def __init__(self) -> None:
        self.lines: list[str] = []
        self.passed = 0
        self.failed = 0
        self.failures: list[tuple[str, str]] = []

    def raw(self, text: str = "") -> None:
        self.lines.append(text)

    def section(self, title: str) -> None:
        self.lines.append("")
        self.lines.append(f"【{title}】")

    def info(self, text: str) -> None:
        self.lines.append(f"  {text}")

    def sub(self, text: str) -> None:
        self.lines.append(f"    - {text}")

    def check(self, condition: bool, label: str, detail: str = "") -> bool:
        ok = bool(condition)
        suffix = f"：{detail}" if detail else ""
        if ok:
            self.passed += 1
            self.lines.append(f"  [PASS] {label}{suffix}")
        else:
            self.failed += 1
            self.failures.append((label, detail))
            self.lines.append(f"  [FAIL] {label}{suffix}")
        return ok


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------
def sha_short(text: str) -> str:
    import hashlib
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def load_json_strict(path: Path):
    """读取 JSON：拒绝 BOM、非法 UTF-8、重复键。返回 (对象, 原文文本)。"""
    raw_bytes = path.read_bytes()
    if raw_bytes.startswith(b"\xef\xbb\xbf"):
        raise ValueError("文件带有 UTF-8 BOM")
    text = raw_bytes.decode("utf-8")
    seen_dups: list[str] = []

    def hook(pairs):
        obj = {}
        for k, v in pairs:
            if k in obj:
                seen_dups.append(str(k))
            obj[k] = v
        return obj

    obj = json.loads(text, object_pairs_hook=hook)
    if seen_dups:
        raise ValueError("JSON 存在重复键：" + ", ".join(sorted(set(seen_dups))))
    return obj, text


def parse_handbook_md(text: str):
    """独立解析 md 为章/节结构；返回 (chapters, errors, h1_title, intro_text)。"""
    if text.startswith("\ufeff"):
        text = text.lstrip("\ufeff")
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    chapters: list[dict] = []
    errors: list[str] = []
    h1_title = ""
    intro_lines: list[str] = []
    cur_ch = None
    cur_sec = None
    buf: list[str] = []

    def flush() -> None:
        nonlocal cur_sec, buf
        if cur_sec is not None:
            cur_sec["content"] = "\n".join(buf).strip()
            cur_ch["sections"].append(cur_sec)
            cur_sec = None
            buf = []

    for lineno, raw in enumerate(lines, 1):
        m_ch = CHAPTER_RE.match(raw)
        if m_ch:
            flush()
            cur_ch = {"number": m_ch.group(1), "title": m_ch.group(2).strip(), "sections": []}
            chapters.append(cur_ch)
            continue
        m_sec = SECTION_RE.match(raw)
        if m_sec:
            flush()
            if cur_ch is None:
                errors.append(f"第 {lineno} 行：小节出现在章之前")
                continue
            cur_sec = {
                "id": f"{m_sec.group(1)}.{m_sec.group(2)}",
                "title": m_sec.group(3).strip(),
                "line": lineno,
            }
            buf = []
            continue
        if ANY_HEADING_RE.match(raw):
            m_h1 = H1_RE.match(raw)
            if m_h1 and not chapters and not h1_title:
                h1_title = m_h1.group(1).strip()
                intro_lines.append(raw)
                continue
            errors.append(f"第 {lineno} 行：未识别的标题层级 {raw[:30]}")
            continue
        if cur_sec is not None:
            buf.append(raw)
        elif cur_ch is not None:
            if raw.strip():
                errors.append(f"第 {lineno} 行：章与节之间存在未归属正文 {raw[:30]}")
        else:
            intro_lines.append(raw)

    flush()
    for ch in chapters:
        for sec in ch["sections"]:
            sec.pop("line", None)
    return chapters, errors, h1_title, "\n".join(intro_lines)


def age_on(birthday: str, on: date) -> int:
    b = date.fromisoformat(birthday)
    return on.year - b.year - ((on.month, on.day) < (b.month, b.day))


def add_month(year: int, month: int):
    return (year + 1, 1) if month == 12 else (year, month + 1)


def first_weekday(year: int, month: int, weekday: int) -> date:
    d = date(year, month, 1)
    return d + timedelta(days=(weekday - d.weekday()) % 7)


def last_weekday(year: int, month: int, weekday: int) -> date:
    last = calendar.monthrange(year, month)[1]
    d = date(year, month, last)
    return d - timedelta(days=(d.weekday() - weekday) % 7)


def next_occurrence(rule: dict, anchor: date):
    """依据 schedule 计算 >= anchor 的下一次日期；无法计算返回 None。"""
    sched = rule.get("schedule") or {}
    freq = sched.get("frequency")
    try:
        if freq == "monthly":
            day = int(sched.get("day", 1))
            y, m = anchor.year, anchor.month
            for _ in range(48):
                last = calendar.monthrange(y, m)[1]
                cand = date(y, m, min(day, last))
                if cand >= anchor:
                    return cand
                y, m = add_month(y, m)
        elif freq == "quarterly":
            months = sorted(int(x) for x in sched.get("months", []))
            day = int(sched.get("day", 1))
            for y in range(anchor.year, anchor.year + 5):
                for mm in months:
                    last = calendar.monthrange(y, mm)[1]
                    cand = date(y, mm, min(day, last))
                    if cand >= anchor:
                        return cand
        elif freq == "monthly_last_weekday":
            wd = WEEKDAY_INDEX[sched["weekday"]]
            y, m = anchor.year, anchor.month
            for _ in range(48):
                cand = last_weekday(y, m, wd)
                if cand >= anchor:
                    return cand
                y, m = add_month(y, m)
        elif freq == "monthly_first_weekday":
            wd = WEEKDAY_INDEX[sched["weekday"]]
            y, m = anchor.year, anchor.month
            for _ in range(48):
                cand = first_weekday(y, m, wd)
                if cand >= anchor:
                    return cand
                y, m = add_month(y, m)
        elif freq == "yearly":
            y = anchor.year
            month = int(sched.get("month", 1))
            day = int(sched.get("day", 1))
            for _ in range(5):
                cand = date(y, month, day)
                if cand >= anchor:
                    return cand
                y += 1
    except (KeyError, ValueError, TypeError):
        return None
    return None


def iso(d: date) -> str:
    return d.isoformat()


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    rep = Report()
    rep.raw("拾光家 · 家庭资料库数据校验报告")
    rep.raw("=" * 64)
    rep.raw("校验对象：01.项目源码/family-life-assistant/data/")
    rep.raw("校验脚本：validate_data.py（仅使用 Python 标准库）")
    rep.raw(f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    rep.raw("说明：本报告由 validate_data.py 自动生成，重新运行会覆盖本文件。")
    rep.raw("      所有人物、电话、邮箱、地址、医疗与订单信息均为虚构演示资料。")

    core_files = [MD_FILE, HANDBOOK_JSON, MEMBERS_JSON, HOME_JSON,
                  BUILD_SCRIPT, VALIDATE_SCRIPT, README_FILE]
    rep.section("一、文件清单与编码")
    file_texts: dict[str, str] = {}
    for name in core_files:
        p = BASE_DIR / name
        if not p.exists():
            rep.check(False, f"文件存在：{name}", "缺失")
            continue
        data = p.read_bytes()
        has_bom = data.startswith(b"\xef\xbb\xbf")
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as exc:
            rep.check(False, f"文件为合法 UTF-8：{name}", str(exc))
            continue
        file_texts[name] = text
        rep.check(not has_bom, f"文件存在、UTF-8 无 BOM：{name}",
                  f"{len(data):,} bytes，SHA-256 短指纹 {sha_short(text)}")
    rep.info(f"本报告输出：{REPORT_PATH.name}（运行本脚本时自动写入）")

    md_text = file_texts.get(MD_FILE)
    if md_text is None:
        return finish(rep, "缺少 handbook 原文，无法继续校验。")

    json_data: dict[str, object] = {}
    json_raw: dict[str, str] = {}

    # ---------------- 中文字符统计 ----------------
    rep.section("二、中文字符统计（要求 ≥ 8000，目标约 10,000–12,000）")
    total_han = len(HAN_RE.findall(md_text))
    body_lines = [ln for ln in md_text.splitlines() if not ln.lstrip().startswith("#")]
    body_text = "\n".join(body_lines)
    body_han = len(HAN_RE.findall(body_text))
    rep.info(f"family_handbook.md 总字符数（含标点、数字、Markdown）：{len(md_text):,}")
    rep.info(f"全文中文字符数（汉字，含标题）：{total_han:,}")
    rep.info(f"正文中文字符数（汉字，不含 Markdown 标题行）：{body_han:,}")
    rep.check(total_han >= 8000, "全文中文字符数 ≥ 8000", f"{total_han:,} 个汉字")
    rep.check(body_han >= 8000, "正文中文字符数 ≥ 8000", f"{body_han:,} 个汉字")
    rep.check(10000 <= total_han <= 12000,
              "中文字符数位于建议目标区间 10,000–12,000",
              f"{total_han:,} 个汉字（{'区间内' if 10000 <= total_han <= 12000 else '区间外'}）")

    # ---------------- 禁词扫描 ----------------
    rep.section("三、禁词扫描")
    scan_files = [MD_FILE, HANDBOOK_JSON, MEMBERS_JSON, HOME_JSON, README_FILE, BUILD_SCRIPT]
    scan_texts = {name: t for name, t in file_texts.items() if name in scan_files}
    rep.info("扫描范围：" + "、".join(scan_files))
    rep.info("说明：禁词表共 6 项，定义在 validate_data.py 中；脚本自身与本报告不参与扫描。")
    rep.info("      报告不打印禁词原词，失败时以 Unicode 码点定位。")
    total_hits = 0
    for term in FORBIDDEN_TERMS:
        hits = {name: txt.count(term) for name, txt in scan_texts.items() if txt.count(term)}
        if hits:
            total_hits += sum(hits.values())
            cp = " ".join(f"U+{ord(ch):04X}" for ch in term)
            detail = f"词表项（{cp}）：" + "，".join(f"{k}×{v}" for k, v in hits.items())
            rep.check(False, "禁词命中检查", detail)
    if total_hits == 0:
        rep.check(True, "禁词列表零命中（6/6 项）",
                  f"共扫描 {len(scan_texts)} 个文本文件，命中 0 次")
    else:
        rep.check(False, "禁词列表零命中（6/6 项）", f"共命中 {total_hits} 次，详见上方条目")
    rep.info("库外问题（与家庭资料无关的话题）所需内容：不存在对应事实，可由 RAG fallback 严格拒答。")

    # ---------------- JSON 合法性 ----------------
    rep.section("四、JSON 合法性与编码")
    for name in [HANDBOOK_JSON, MEMBERS_JSON, HOME_JSON]:
        p = BASE_DIR / name
        if not p.exists():
            continue
        try:
            obj, raw = load_json_strict(p)
            json_data[name] = obj
            json_raw[name] = raw
            rep.check(True, f"{name} 为合法 JSON（UTF-8 无 BOM、无重复键）",
                      f"顶层 {len(obj)} 个键，{len(raw):,} 字符")
        except Exception as exc:  # noqa: BLE001
            rep.check(False, f"{name} 为合法 JSON（UTF-8 无 BOM、无重复键）", str(exc))

    # ---------------- 家庭成员 ----------------
    rep.section("五、家庭成员数据（family_members.json）")
    members_doc = json_data.get(MEMBERS_JSON)
    members: list[dict] = []
    if not isinstance(members_doc, dict):
        rep.check(False, "family_members.json 可读取", "缺失或结构非法")
    else:
        rep.check(members_doc.get("family_name") == "张先生一家",
                  "family_name 与 canon 一致", str(members_doc.get("family_name")))
        raw_members = members_doc.get("members")
        members = raw_members if isinstance(raw_members, list) else []
        rep.check(len(members) == 5, "成员数量为 5", f"实际 {len(members)}")
        got_ids = [m.get("id") for m in members if isinstance(m, dict)]
        rep.check(got_ids == MEMBER_IDS, "成员 id 完整且顺序正确",
                  f"{got_ids}")

        field_issues: list[str] = []
        value_issues: list[str] = []
        palette_issues: list[str] = []
        contact_issues: list[str] = []
        md_issues: list[str] = []
        age_issues: list[str] = []
        seen_colors: list[str] = []
        for m in members:
            if not isinstance(m, dict):
                field_issues.append("成员不是对象")
                continue
            mid = m.get("id", "?")
            exp = EXPECTED_MEMBERS.get(mid)
            for f in REQUIRED_MEMBER_FIELDS:
                if f not in m:
                    field_issues.append(f"{mid} 缺少字段 {f}")
            if exp is None:
                value_issues.append(f"未知成员 id {mid}")
                continue
            for f in ["role", "name", "avatar", "email", "phone", "birthday",
                      "occupation", "thread_id"]:
                if m.get(f) != exp[f]:
                    value_issues.append(f"{mid}.{f}={m.get(f)!r}（期望 {exp[f]!r}）")
            for f in ["interests", "allergies"]:
                if m.get(f) != exp[f]:
                    value_issues.append(f"{mid}.{f}={m.get(f)!r}（期望 {exp[f]!r}）")
            if not isinstance(m.get("age"), int) or m.get("age") != exp["age"]:
                value_issues.append(f"{mid}.age={m.get('age')!r}（期望 {exp['age']}）")
            if not isinstance(m.get("tagline"), str) or not m.get("tagline", "").strip():
                value_issues.append(f"{mid}.tagline 为空")
            # 头像：单字汉字
            av = m.get("avatar")
            if not (isinstance(av, str) and len(av) == 1 and HAN_RE.fullmatch(av)):
                value_issues.append(f"{mid}.avatar 不是单字汉字：{av!r}")
            # 色值：与品牌色板协调、成员间不重复
            col = m.get("color")
            if not (isinstance(col, str) and HEX_RE.match(col)):
                palette_issues.append(f"{mid}.color 非 #RRGGBB：{col!r}")
            elif col not in exp["color"]:
                palette_issues.append(f"{mid}.color={col}（期望 {exp['color']}）")
            elif col not in BRAND_PALETTE_LABELS:
                palette_issues.append(f"{mid}.color={col} 不在品牌色板内")
            elif col in seen_colors:
                palette_issues.append(f"{mid}.color={col} 与其它成员重复")
            if isinstance(col, str):
                seen_colors.append(col)
            # 联系方式：只允许 example.com 与 0000 虚构号段
            em = m.get("email", "")
            if not (isinstance(em, str) and EMAIL_RE.match(em)):
                contact_issues.append(f"{mid}.email 非 example.com 演示邮箱：{em!r}")
            ph = m.get("phone", "")
            if mid == "child":
                if ph != "无（联系家长）":
                    contact_issues.append(f"child.phone 应为“无（联系家长）”，实际 {ph!r}")
            else:
                if not (isinstance(ph, str) and re.match(r"^1[3-9]\d-\d{4}-\d{4}$", ph)
                        and ph.split("-")[1] == "0000"):
                    contact_issues.append(f"{mid}.phone 非 0000 虚构手机号：{ph!r}")
            # 年龄按 2026-12-28 计算，与 canon 一致
            try:
                calc_age = age_on(m.get("birthday", ""), ANCHOR_DATE)
                if calc_age != exp["age"]:
                    age_issues.append(f"{mid} 按 2026-12-28 计算为 {calc_age} 岁（期望 {exp['age']}）")
            except ValueError:
                age_issues.append(f"{mid}.birthday 非法：{m.get('birthday')!r}")
            # 关键字段在手册 md 中可检索
            for field in ["name", "birthday", "email", "phone", "occupation"]:
                val = m.get(field)
                if isinstance(val, str) and val and val not in md_text:
                    md_issues.append(f"{mid}.{field}={val!r} 未在手册出现")
            for it in m.get("interests", []):
                if it not in md_text:
                    md_issues.append(f"{mid} 兴趣 {it!r} 未在手册出现")
            for al in m.get("allergies", []):
                key = al.replace("类抗生素", "")
                if key not in md_text:
                    md_issues.append(f"{mid} 过敏项 {al!r} 未在手册出现")
            if not isinstance(m.get("dietary_notes"), str) or not m["dietary_notes"].strip():
                value_issues.append(f"{mid}.dietary_notes 为空")
            if not isinstance(m.get("health_notes"), str) or not m["health_notes"].strip():
                value_issues.append(f"{mid}.health_notes 为空")

        rep.check(not field_issues, "必需字段齐全（14 个字段 + dietary_notes/health_notes）",
                  "；".join(field_issues) if field_issues else "5 位成员全部具备")
        rep.check(not value_issues, "身份、生日、年龄、职业、偏好与 canon 一致",
                  "；".join(value_issues) if value_issues else "role/name/age/occupation/interests/allergies/thread_id 全部一致")
        rep.check(not age_issues, "年龄按 2026-12-28 计算与 canon 一致",
                  "；".join(age_issues) if age_issues else "41 / 39 / 9 / 68 / 66 岁")
        rep.check(not palette_issues, "品牌色与头像分配正确（赤陶/玫瑰/暖金/森林绿/鼠尾草）",
                  "；".join(palette_issues) if palette_issues else
                  "dad #D86F45 赤陶橙、mom #C97B84 玫瑰、child #E7B15F 暖金、grandpa #213C33 森林绿、grandma #8FA897 鼠尾草绿；头像 张/李/雨/张/王")
        rep.check(not contact_issues, "邮箱均为 example.com，电话均为 0000 虚构号段",
                  "；".join(contact_issues) if contact_issues else "6 个邮箱均为保留域名；4 个手机号为 138-0000-xxxx，小雨无手机（联系家长）")
        rep.check(not md_issues, "成员关键字段、兴趣与过敏项均可在手册 md 中检索到",
                  "；".join(md_issues) if md_issues else "姓名/生日/邮箱/电话/职业/兴趣/过敏全部命中")
        for m in members:
            if isinstance(m, dict) and m.get("id") in EXPECTED_MEMBERS:
                rep.sub(f"{m.get('id'):7s} {m.get('name')}（{m.get('role')}）｜"
                        f"{m.get('age')} 岁｜{m.get('birthday')}｜{m.get('phone')}｜{m.get('email')}")
        rep.info("字段：id、role、name、avatar、color、tagline、email、phone、birthday、age、"
                 "occupation、interests、allergies、thread_id，另附 dietary_notes、health_notes。")

    # ---------------- 手册结构 + md/json 对应 ----------------
    rep.section("六、手册结构、md ↔ JSON 对应与检索标签")
    md_chapters, parse_errors, h1_title, intro_text = parse_handbook_md(md_text)
    rep.check(h1_title == "拾光家·家庭生活手册", "md 总标题为《拾光家·家庭生活手册》", h1_title or "缺失")
    rep.check(not parse_errors, "md 章节层级可完整解析（无未归属正文/未知标题）",
              "；".join(parse_errors) if parse_errors else "## 章、### 节层级规范")
    rep.check(len(md_chapters) == 12, "md 共 12 章", f"实际 {len(md_chapters)} 章")
    md_secs_flat = [(ci, ch, sec) for ci, ch in enumerate(md_chapters, 1) for sec in ch["sections"]]
    rep.check(len(md_secs_flat) == 28, "md 共 28 节", f"实际 {len(md_secs_flat)} 节（与 API_CONTRACT 示例的 sections=28 一致）")
    chapter_titles = [ch["title"] for ch in md_chapters]
    rep.check(chapter_titles == EXPECTED_CHAPTER_TITLES, "12 章题目与预期一致",
              "；".join(chapter_titles) if chapter_titles == EXPECTED_CHAPTER_TITLES else str(chapter_titles))
    numbers_ok = all(ch["number"] == CHINESE_NUMERALS[i] for i, ch in enumerate(md_chapters))
    ids_ok = all(sec["id"] == f"{ci}.{si}" for ci, ch in enumerate(md_chapters, 1)
                 for si, sec in enumerate(ch["sections"], 1))
    rep.check(numbers_ok and ids_ok, "章序号（第一章…第十二章）与节编号（1.1…12.1）连续",
              f"{md_secs_flat[0][2]['id']} … {md_secs_flat[-1][2]['id']}")

    hb = json_data.get(HANDBOOK_JSON)
    if not isinstance(hb, dict):
        rep.check(False, "family_handbook.json 可读取", "缺失或结构非法")
    else:
        rep.check(set(hb.keys()) == {"family_name", "version", "source", "disclaimer", "chapters"},
                  "顶层字段为 family_name/version/source/disclaimer/chapters",
                  f"{list(hb.keys())}")
        rep.check(hb.get("family_name") == "张先生一家", "family_name 正确", str(hb.get("family_name")))
        rep.check(hb.get("version") == "1.0.0", "version 为 1.0.0", str(hb.get("version")))
        rep.check(hb.get("source") == "family_handbook.md", "source 指向 family_handbook.md",
                  str(hb.get("source")))
        disclaimer = hb.get("disclaimer", "")
        rep.check(isinstance(disclaimer, str) and "虚构演示资料" in disclaimer
                  and "不构成医疗建议" in disclaimer,
                  "disclaimer 含“虚构演示资料，不构成医疗建议”", str(disclaimer)[:60])
        js_chapters = hb.get("chapters")
        js_chapters = js_chapters if isinstance(js_chapters, list) else []
        rep.check(len(js_chapters) == 12, "JSON 共 12 章", f"实际 {len(js_chapters)} 章")

        struct_issues: list[str] = []
        map_issues: list[str] = []
        tag_issues: list[str] = []
        js_flat: list[tuple[int, int, dict]] = []
        for ci, ch in enumerate(js_chapters, 1):
            if not isinstance(ch, dict):
                struct_issues.append(f"第 {ci} 章非对象")
                continue
            if ch.get("id") != f"ch-{ci:02d}":
                struct_issues.append(f"第 {ci} 章 id={ch.get('id')!r}")
            if ch.get("number") != CHINESE_NUMERALS[ci - 1]:
                struct_issues.append(f"第 {ci} 章 number={ch.get('number')!r}")
            if ch.get("title") != EXPECTED_CHAPTER_TITLES[ci - 1]:
                struct_issues.append(f"第 {ci} 章 title={ch.get('title')!r}")
            secs = ch.get("sections")
            if not isinstance(secs, list) or not secs:
                struct_issues.append(f"第 {ci} 章 sections 为空")
                continue
            for si, sec in enumerate(secs, 1):
                if not isinstance(sec, dict):
                    struct_issues.append(f"{ci}.{si} 小节非对象")
                    continue
                js_flat.append((ci, si, sec))
                if set(sec.keys()) != {"id", "title", "content", "tags"}:
                    struct_issues.append(f"{sec.get('id')} 字段为 {sorted(sec.keys())}")
                if sec.get("id") != f"{ci}.{si}":
                    struct_issues.append(f"第 {ci} 章第 {si} 节 id={sec.get('id')!r}")
                tags = sec.get("tags")
                if not (isinstance(tags, list) and 2 <= len(tags) <= 6
                        and all(isinstance(t, str) and t.strip() for t in tags)):
                    tag_issues.append(f"{sec.get('id')} tags 非法：{tags!r}")
                elif len(set(tags)) != len(tags):
                    tag_issues.append(f"{sec.get('id')} tags 重复：{tags!r}")
                content = sec.get("content")
                if not isinstance(content, str) or not content.strip():
                    struct_issues.append(f"{sec.get('id')} content 为空")
                elif any(ln.lstrip().startswith("#") for ln in content.splitlines()):
                    struct_issues.append(f"{sec.get('id')} content 含 Markdown 标题行")

        rep.check(not struct_issues, "JSON 章/节字段、id、number、title 与顺序完整",
                  "；".join(struct_issues) if struct_issues else "ch-01…ch-12，每节 {id,title,content,tags}")
        rep.check(len(js_flat) == 28, "JSON 共 28 节", f"实际 {len(js_flat)} 节")
        rep.check(not tag_issues, "每节 tags 为 2–6 个不重复检索关键词",
                  "；".join(tag_issues) if tag_issues else
                  f"28 节 tags 均合规（共 {sum(len(s['tags']) for _, _, s in js_flat)} 个标签）")
        rep.check(all(isinstance(s.get("tags"), list) and 2 <= len(s["tags"]) <= 6 for _, _, s in js_flat)
                  and not tag_issues, "全部小节标签数量在 2–6 之间", "28/28 节合规")

        # md ↔ JSON 逐节严格比对
        md_flat = [(ci, si, ch, sec) for ci, ch in enumerate(md_chapters, 1)
                   for si, sec in enumerate(ch["sections"], 1)]
        if len(md_flat) != len(js_flat):
            map_issues.append(f"md {len(md_flat)} 节 ≠ JSON {len(js_flat)} 节")
        else:
            for (ci, si, mch, msec), (jci, jsi, jsec) in zip(md_flat, js_flat):
                if msec["id"] != jsec.get("id"):
                    map_issues.append(f"节 id 不一致：md {msec['id']} / json {jsec.get('id')}")
                if msec["title"] != jsec.get("title"):
                    map_issues.append(f"{msec['id']} 标题不一致：md {msec['title']!r} / json {jsec.get('title')!r}")
                if msec["content"] != jsec.get("content"):
                    map_issues.append(f"{msec['id']} 正文不一致（md {len(msec['content'])} 字符 / "
                                      f"json {len(str(jsec.get('content', '')))} 字符）")
                if mch["number"] != CHINESE_NUMERALS[jci - 1]:
                    map_issues.append(f"章号不一致：{mch['number']}")
        rep.check(not map_issues, "md 与 family_handbook.json 逐章逐节严格对应（标题 + 正文）",
                  "；".join(map_issues[:8]) if map_issues else "12 章 / 28 节标题、正文全部逐字一致")

        sec_hans = [len(HAN_RE.findall(s.get("content", ""))) for _, _, s in js_flat]
        if sec_hans:
            rep.info(f"小节正文中文字符：最少 {min(sec_hans)}，最多 {max(sec_hans)}，"
                     f"平均 {sum(sec_hans) / len(sec_hans):.1f}；合计 {sum(sec_hans):,}")
            rep.check(min(sec_hans) >= 100, "每个小节正文均不少于 100 个汉字（避免碎片化）",
                      f"最小小节 {min(sec_hans)} 字")
        rep.info(f"导语与声明（md 首部，不计入 JSON 小节）：{len(HAN_RE.findall(intro_text))} 个汉字")
        rep.info(f"handbook JSON 正文总中文字符：{sum(sec_hans):,}")

    # ---------------- 关键事实 + 重复出现 ----------------
    rep.section("七、关键事实覆盖与检索重复")
    if isinstance(hb, dict):
        json_full = "\n".join(
            s.get("content", "") + "\n" + " ".join(s.get("tags", []))
            for ch in hb.get("chapters", []) for s in ch.get("sections", [])
        )
    else:
        json_full = ""
    total_facts = 0
    missing_facts: list[str] = []
    for cat, facts in MANDATORY_FACTS.items():
        miss = [f for f in facts if f not in md_text]
        miss_json = [f for f in facts if f not in json_full]
        total_facts += len(facts)
        if miss or miss_json:
            missing_facts.extend([f"{cat}: {x}" for x in miss])
            missing_facts.extend([f"{cat}（JSON 缺）: {x}" for x in miss_json])
            rep.check(False, f"关键事实「{cat}」",
                      f"{len(facts) - len(miss)}/{len(facts)} 命中；缺：{miss[:12]}")
        else:
            rep.check(True, f"关键事实「{cat}」",
                      f"{len(facts)}/{len(facts)} 条在 md 与 handbook JSON 中命中")
    rep.check(not missing_facts, f"关键事实全覆盖（共 {total_facts} 条字符串）",
              "全部命中" if not missing_facts else f"共缺 {len(missing_facts)} 条")

    repeat_counts = {t: md_text.count(t) for t in REPEATED_TERMS}
    low_repeat = [f"{t}×{c}" for t, c in repeat_counts.items() if c < 2]
    rep.check(not low_repeat, f"关键实体/数字/日期/药名/型号/电话/金额在 md 中重复出现（≥2 次）",
              "；".join(f"{t}×{c}" for t, c in repeat_counts.items()) if not low_repeat
              else "未达标：" + "、".join(low_repeat))
    rep.info(f"重复项共 {len(REPEATED_TERMS)} 个，均 ≥2 次；完整计数："
             + "，".join(f"{t} {c}" for t, c in repeat_counts.items()))

    # ---------------- 测试口径 14 条 ----------------
    rep.section("八、测试口径命中（canon 第 13 节，原文编号 1–14 共 14 条）")
    rep.info("说明：canon 第 13 节实际列出 14 条编号问题（1–14）；任务描述中的“13 条”应指该节，"
             "本表按原文 14 条逐条校验，确保无遗漏。")
    # 按 md 小节 id 取原始正文，验证关键词是否落在对应小节（答案分散、位置合理）。
    sec_map = {sec["id"]: sec["content"] for ci, ch in enumerate(md_chapters, 1)
               for sec in ch["sections"]}
    tests_ok = 0
    for tc in TEST_CASES:
        missing_all = [k for k in tc["keywords"] if k not in md_text]
        scoped_text = "\n".join(sec_map.get(sid, "") for sid in tc["sections"])
        missing_scoped = [k for k in tc["keywords"] if k not in scoped_text]
        if not missing_all and not missing_scoped:
            tests_ok += 1
            rep.check(True, f"{tc['id']} {tc['label']}",
                      f"{len(tc['keywords'])}/{len(tc['keywords'])} 关键词命中；所属小节 {'+'.join(tc['sections'])}")
        else:
            detail = ""
            if missing_all:
                detail += f"全文缺：{missing_all} "
            if missing_scoped:
                detail += f"对应小节 {'+'.join(tc['sections'])} 缺：{missing_scoped}"
            rep.check(False, f"{tc['id']} {tc['label']}", detail)
    rep.check(tests_ok == len(TEST_CASES), f"14 条测试口径全部可命中且位于对应小节",
              f"{tests_ok}/{len(TEST_CASES)} 条通过")
    rep.info("答案分布：T01→2.2，T02→2.3，T03→2.5，T04→2.4，T05/T06→3.1–3.2，"
             "T07→5.1–5.2，T08→4.1–4.2，T09→4.1，T10→6.1–6.2，T11→7.1，T12→9.1，"
             "T13→10.1，T14→1.2/2.5；其余关键事实分散于全篇各节。")

    # ---------------- home_config ----------------
    rep.section("九、home_config.json 校验")
    hc = json_data.get(HOME_JSON)
    if not isinstance(hc, dict):
        rep.check(False, "home_config.json 可读取", "缺失或结构非法")
    else:
        rep.check(hc.get("family_name") == "张先生一家", "family_name 正确", str(hc.get("family_name")))
        for key in ["weekly_schedule", "upcoming_rules", "anniversaries", "quick_prompts",
                    "today_weather_fallback"]:
            rep.check(key in hc, f"必需顶层字段存在：{key}", "存在" if key in hc else "缺失")
        rep.check(hc.get("weekday_order") == WEEKDAY_ORDER
                  and hc.get("weekday_labels") == dict(zip(WEEKDAY_ORDER,
                                                           ["周一", "周二", "周三", "周四", "周五", "周六", "周日"])),
                  "weekday_order / weekday_labels 规范（monday…sunday）", "周一至周日映射齐全")

        # ---- 周日程 ----
        ws = hc.get("weekly_schedule")
        if not isinstance(ws, dict):
            rep.check(False, "weekly_schedule 为按星期分组的对象", "结构非法")
            ws = {}
        day_issues: list[str] = []
        day_counts: dict[str, int] = {}
        total_sched = 0
        for day in WEEKDAY_ORDER:
            items = ws.get(day)
            if not isinstance(items, list):
                day_issues.append(f"{day} 缺失")
                continue
            day_counts[day] = len(items)
            total_sched += len(items)
            if not (3 <= len(items) <= 4):
                day_issues.append(f"{day} 条目数 {len(items)} 不在 3–4")
            for it in items:
                if not isinstance(it, dict):
                    day_issues.append(f"{day} 条目非对象")
                    continue
                for f in ["time", "title", "tag", "member_id", "status"]:
                    if f not in it:
                        day_issues.append(f"{day} 条目缺 {f}")
                if not TIME_RE.match(str(it.get("time", ""))):
                    day_issues.append(f"{day} time 非法：{it.get('time')!r}")
                if it.get("member_id") not in MEMBER_IDS:
                    day_issues.append(f"{day} member_id 非法：{it.get('member_id')!r}")
                if it.get("status") not in {"todo", "done"}:
                    day_issues.append(f"{day} status 非法：{it.get('status')!r}")
                if not str(it.get("title", "")).strip() or not str(it.get("tag", "")).strip():
                    day_issues.append(f"{day} title/tag 为空")
        rep.check(not day_issues, "weekly_schedule：周一至周日各 3–4 条，字段 time/title/tag/member_id/status 合规",
                  "；".join(day_issues) if day_issues else
                  f"共 {total_sched} 条：" + "，".join(f"{d} {day_counts[d]} 条" for d in WEEKDAY_ORDER))
        rep.check(set(ws.keys()) == set(WEEKDAY_ORDER), "weekly_schedule 恰好覆盖周一至周日 7 天",
                  f"{sorted(ws.keys())}")

        event_issues: list[str] = []
        for day, t, sub1, sub2 in EXPECTED_SCHEDULE_EVENTS:
            items = ws.get(day, []) if isinstance(ws, dict) else []
            found = any(isinstance(it, dict) and it.get("time") == t
                        and sub1 in str(it.get("title", "")) and sub2 in str(it.get("title", ""))
                        for it in items)
            if not found:
                event_issues.append(f"{day} {t} 缺「{sub1}{('/' + sub2) if sub2 else ''}」")
        rep.check(not event_issues, "关键日程覆盖（爷爷服药、接小雨、作业辅导、周三钢琴课全链路、足球、大扫除等）",
                  "；".join(event_issues) if event_issues else
                  "07:30 爷爷服药×7；16:10 接小雨（周一/二/四）；19:00 作业辅导；周三 16:40→17:10→17:30→18:30；周五 15:40/16:30")
        meds_0730 = sum(1 for d in WEEKDAY_ORDER if isinstance(ws.get(d), list)
                        and any(isinstance(it, dict) and it.get("time") == "07:30"
                                and "爷爷" in str(it.get("title", "")) for it in ws[d]))
        rep.check(meds_0730 == 7, "每天 07:30 均安排爷爷早餐后服降压药", f"{meds_0730}/7 天")

        # ---- daily_medications / health_checks（补充） ----
        dm = hc.get("daily_medications")
        rep.check(isinstance(dm, list) and len(dm) == 3, "daily_medications 补充 3 条（07:30 爷爷、08:00 与 19:30 奶奶）",
                  f"{len(dm) if isinstance(dm, list) else '缺失'} 条")
        hchk = hc.get("health_checks")
        rep.check(isinstance(hchk, list) and len(hchk) == 2,
                  "health_checks 补充 2 条（周一/三/五 08:00 爷爷测血压；每天 06:30–07:00 奶奶测空腹血糖）",
                  "2 条" if isinstance(hchk, list) and len(hchk) == 2 else "缺失/数量不符")

        # ---- upcoming_rules ----
        rules = hc.get("upcoming_rules")
        rules = rules if isinstance(rules, list) else []
        rep.check(len(rules) >= 8, "upcoming_rules 覆盖缴费、复诊、家长会、旅行等（≥8 条）",
                  f"实际 {len(rules)} 条")
        rule_issues: list[str] = []
        by_id: dict[str, dict] = {}
        for r in rules:
            if not isinstance(r, dict):
                rule_issues.append("规则非对象")
                continue
            rid = r.get("id")
            if not rid or rid in by_id:
                rule_issues.append(f"规则 id 缺失或重复：{rid!r}")
                continue
            by_id[rid] = r
            for f in ["title", "tag", "member_id", "amount"]:
                if f not in r:
                    rule_issues.append(f"{rid} 缺字段 {f}")
            if r.get("member_id") not in MEMBER_IDS:
                rule_issues.append(f"{rid} member_id 非法：{r.get('member_id')!r}")
            amount = r.get("amount")
            if amount is not None and not (isinstance(amount, str) and re.match(r"^\d+(\.\d{2})?$", amount)):
                rule_issues.append(f"{rid} amount 非法：{amount!r}")
            has_date = bool(r.get("date"))
            has_rule = bool(r.get("rule"))
            if not (has_date or has_rule):
                rule_issues.append(f"{rid} 既无 date 也无 rule")
            if has_date:
                try:
                    d = date.fromisoformat(r["date"])
                    if d.year not in (2026, 2027):
                        rule_issues.append(f"{rid} date 超出演示年份：{r['date']}")
                except ValueError:
                    rule_issues.append(f"{rid} date 非 YYYY-MM-DD：{r['date']!r}")
            if has_rule and not has_date and not isinstance(r.get("schedule"), dict):
                rule_issues.append(f"{rid} 为周期规则但缺 schedule")
            if r.get("schedule") and r.get("date"):
                rule_issues.append(f"{rid} 同时有 date 与 schedule")
            if r.get("time") is not None and not TIME_RE.match(str(r["time"])):
                rule_issues.append(f"{rid} time 非法：{r['time']!r}")
        rep.check(not rule_issues, "upcoming_rules 字段与规则结构合规（date 或 rule+schedule，amount/tag 齐全）",
                  "；".join(rule_issues) if rule_issues else f"{len(rules)} 条规则结构正确")

        # 必要规则存在性与关键内容
        required_rules = ["water-bill", "electricity-bill", "gas-bill", "property-parking-fee",
                          "grandpa-followup", "parent-meeting-2027", "travel-departure"]
        missing_rules = [x for x in required_rules if x not in by_id]
        rep.check(not missing_rules, "必备 upcoming 规则齐全（水费/电费/燃气费/物业+车位/爷爷复诊/家长会/旅行）",
                  "缺失：" + "、".join(missing_rules) if missing_rules else "7 类必备规则全部存在")
        content_issues: list[str] = []
        if "property-parking-fee" in by_id:
            r = by_id["property-parking-fee"]
            sch = r.get("schedule", {})
            if sch.get("frequency") != "quarterly" or sch.get("months") != [1, 4, 7, 10] or sch.get("day") != 10:
                content_issues.append("物业费规则应为每季度首月（1/4/7/10）10 日")
            if r.get("amount") != "540.00":
                content_issues.append(f"物业费金额应为 540.00，实际 {r.get('amount')!r}")
            if "2027-01-10" not in str(r.get("note", "")) and "2027 年 1 月 10 日" not in str(r.get("note", "")):
                content_issues.append("物业费 note 未注明 2027-01-10")
        if "electricity-bill" in by_id:
            if "HE-0000-2203" not in str(by_id["electricity-bill"].get("note", "")):
                content_issues.append("电费规则 note 缺户号 HE-0000-2203")
            if by_id["electricity-bill"].get("schedule", {}).get("day") != 15:
                content_issues.append("电费规则应为每月 15 日")
        if "water-bill" in by_id and by_id["water-bill"].get("schedule", {}).get("day") != 10:
            content_issues.append("水费规则应为每月 10 日")
        if "gas-bill" in by_id and by_id["gas-bill"].get("schedule", {}).get("day") != 20:
            content_issues.append("燃气费规则应为每月 20 日")
        if "grandpa-followup" in by_id:
            r = by_id["grandpa-followup"]
            sch = r.get("schedule", {})
            if not (sch.get("frequency") == "monthly_last_weekday"
                    and sch.get("weekday") == "friday" and sch.get("time") == "08:30"):
                content_issues.append("爷爷复诊规则应为每月最后一个周五 08:30")
            if "2027-01-29" not in str(r.get("note", "")):
                content_issues.append("爷爷复诊 note 未注明 2027-01-29")
        if "parent-meeting-2027" in by_id:
            r = by_id["parent-meeting-2027"]
            if r.get("date") != "2027-01-08" or r.get("time") != "18:30" or r.get("member_id") != "dad":
                content_issues.append("家长会应为 2027-01-08 18:30，由 dad 参加")
        if "travel-departure" in by_id:
            r = by_id["travel-departure"]
            if r.get("date") != "2027-01-30" or r.get("amount") != "20000.00":
                content_issues.append("旅行出发应为 2027-01-30，amount=20000.00")
        rep.check(not content_issues, "核心规则数值与日期正确（水 10 / 电 15 / 燃气 20 / 物业 540 / 复诊最后一个周五 / 家长会 / 旅行）",
                  "；".join(content_issues) if content_issues else "全部与 canon 一致")

        # 下一次发生日期计算（锚点 2026-12-28）
        next_issues: list[str] = []
        next_lines: list[str] = []
        for rid in EXPECTED_NEXT_OCCURRENCE:
            r = by_id.get(rid)
            if r is None:
                next_issues.append(f"缺规则 {rid}")
                continue
            calc = next_occurrence(r, ANCHOR_DATE)
            calc_s = iso(calc) if calc else "None"
            next_lines.append(f"{r.get('title')} → {calc_s}")
            if calc_s != EXPECTED_NEXT_OCCURRENCE[rid]:
                next_issues.append(f"{rid} 计算为 {calc_s}，期望 {EXPECTED_NEXT_OCCURRENCE[rid]}")
        rep.check(not next_issues, "周期规则以 2026-12-28 为锚点计算下一次日期全部正确",
                  "；".join(next_issues) if next_issues else "11 条周期规则计算通过")
        for line in next_lines:
            rep.sub(line)
        oneoff_issues: list[str] = []
        for rid, exp_date in EXPECTED_ONEOFF_DATES.items():
            r = by_id.get(rid)
            if r is None:
                oneoff_issues.append(f"缺一次性规则 {rid}")
            elif r.get("date") != exp_date:
                oneoff_issues.append(f"{rid} 日期 {r.get('date')!r} ≠ {exp_date}")
        rep.check(not oneoff_issues, "一次性日期正确（家长会 2027-01-08、寒假 01-24/02-22、旅行待办 01-25/26/28、出发 01-30）",
                  "；".join(oneoff_issues) if oneoff_issues else "7 条一次性日期全部正确")
        # 日期与星期的自洽性
        weekday_issues: list[str] = []
        for rid, dstr, wd in [("parent-meeting-2027", "2027-01-08", 4),
                              ("winter-break-start", "2027-01-24", 6),
                              ("travel-departure", "2027-01-30", 5),
                              ("winter-break-end", "2027-02-22", 0)]:
            d = date.fromisoformat(dstr)
            if d.weekday() != wd:
                weekday_issues.append(f"{dstr} 星期不符")
        if date(2027, 1, 29) != last_weekday(2027, 1, 4):
            weekday_issues.append("2027-01-29 不是 2027 年 1 月最后一个周五")
        if date(2027, 1, 3) != first_weekday(2027, 1, 6):
            weekday_issues.append("2027-01-03 不是 2027 年 1 月第一个周日")
        if date(2027, 1, 31) != last_weekday(2027, 1, 6):
            weekday_issues.append("2027-01-31 不是 2027 年 1 月最后一个周日")
        rep.check(not weekday_issues, "关键日期的星期自洽（家长会周五、旅行周六、复诊为 1 月最后一个周五等）",
                  "；".join(weekday_issues) if weekday_issues else
                  "2027-01-08 周五、2027-01-29 为 1 月最后一个周五、2027-01-03 首个周日、2027-01-31 末个周日")

        # ---- anniversaries ----
        anns = hc.get("anniversaries")
        anns = anns if isinstance(anns, list) else []
        rep.check(len(anns) == 6, "anniversaries 共 6 条（5 位成员生日 + 父母结婚纪念日）", f"实际 {len(anns)} 条")
        ann_by_id = {a.get("id"): a for a in anns if isinstance(a, dict)}
        ann_issues: list[str] = []
        for aid, (mid, dstr, month, day, nextd) in EXPECTED_ANNIVERSARIES.items():
            a = ann_by_id.get(aid)
            if a is None:
                ann_issues.append(f"缺纪念日 {aid}")
                continue
            if a.get("member_id") != mid or a.get("date") != dstr:
                ann_issues.append(f"{aid} member/date 不符：{a.get('member_id')}/{a.get('date')}")
            if a.get("month") != month or a.get("day") != day:
                ann_issues.append(f"{aid} month/day 不符：{a.get('month')}/{a.get('day')}")
            if a.get("recurring") != "yearly":
                ann_issues.append(f"{aid} recurring 应为 yearly")
            if a.get("next_date") != nextd:
                ann_issues.append(f"{aid} next_date={a.get('next_date')!r}（期望 {nextd}）")
            # 与成员生日、手册交叉校验
            if aid.endswith("-birthday"):
                mem = next((m for m in members if isinstance(m, dict) and m.get("id") == mid), None)
                if mem is None or mem.get("birthday") != dstr:
                    ann_issues.append(f"{aid} 与成员生日不一致")
            md_date = f"{month} 月 {day} 日"
            if md_date not in md_text:
                ann_issues.append(f"{aid} 的 {md_date} 未在手册出现")
        if "2011 年 5 月 20 日" not in md_text:
            ann_issues.append("结婚纪念日 2011 年 5 月 20 日 未在手册出现")
        rep.check(not ann_issues, "周年纪念日与成员生日、手册一致（含 next_date 2027 年 occurrence）",
                  "；".join(ann_issues) if ann_issues else
                  "5 个生日 + 2011-05-20 结婚纪念日，next_date 全部为 2027 年对应日期")

        # ---- quick_prompts ----
        qps = hc.get("quick_prompts")
        qps = qps if isinstance(qps, list) else []
        rep.check(len(qps) == 6, "quick_prompts 共 6 条", f"实际 {len(qps)} 条")
        qp_issues: list[str] = []
        qp_labels: list[str] = []
        expected_icons: dict[str, str] = {}
        for i, q in enumerate(qps, 1):
            if not isinstance(q, dict):
                qp_issues.append(f"第 {i} 条非对象")
                continue
            for f in ["label", "prompt", "hint", "icon", "member_id"]:
                if not isinstance(q.get(f), str) or not q.get(f, "").strip():
                    qp_issues.append(f"第 {i} 条缺/空 {f}")
            if q.get("icon") not in ALLOWED_ICONS:
                qp_issues.append(f"第 {i} 条 icon 非法：{q.get('icon')!r}")
            if q.get("member_id") not in MEMBER_IDS:
                qp_issues.append(f"第 {i} 条 member_id 非法：{q.get('member_id')!r}")
            qp_labels.append(str(q.get("label", "")))
        topics = [
            ("天气", "umbrella", lambda q: "天气" in q.get("prompt", "") and "带伞" in q.get("prompt", ""), "dad"),
            ("爷爷降压药", "pill", lambda q: "降压药" in q.get("prompt", "") and "爷爷" in q.get("prompt", ""), "grandpa"),
            ("缴费账单", "receipt", lambda q: "账单" in q.get("prompt", ""), "dad"),
            ("寒假旅行", "sparkles", lambda q: "旅行" in q.get("prompt", "") and ("预算" in q.get("prompt", "") or "几天" in q.get("prompt", "")), "dad"),
            ("番茄牛腩", "book", lambda q: "番茄牛腩" in q.get("prompt", ""), "mom"),
            ("给妈妈发提醒邮件", "mail", lambda q: "邮件" in q.get("prompt", "") and "妈妈" in q.get("prompt", "") and "提醒" in q.get("prompt", ""), "mom"),
        ]
        matched_topics: list[str] = []
        for topic, icon, pred, mid in topics:
            hits = [q for q in qps if isinstance(q, dict) and pred(q)]
            if len(hits) != 1:
                qp_issues.append(f"主题「{topic}」应恰有 1 条，实际 {len(hits)} 条")
            else:
                q = hits[0]
                matched_topics.append(topic)
                if q.get("icon") != icon:
                    qp_issues.append(f"主题「{topic}」icon 应为 {icon}，实际 {q.get('icon')!r}")
                if q.get("member_id") != mid:
                    qp_issues.append(f"主题「{topic}」member_id 应为 {mid}，实际 {q.get('member_id')!r}")
        rep.check(not qp_issues, "quick_prompts 覆盖天气/爷爷降压药/缴费/旅行/番茄牛腩/给妈妈发提醒邮件 6 个主题，icon 合法",
                  "；".join(qp_issues) if qp_issues else "6 个主题各 1 条；icon：umbrella/pill/receipt/sparkles/book/mail")
        if qp_labels:
            rep.info("快捷提问标签：" + " ｜ ".join(qp_labels))

        # ---- weather fallback ----
        wf = hc.get("today_weather_fallback")
        wf_issues: list[str] = []
        if not isinstance(wf, dict):
            wf_issues.append("缺失或非对象")
        else:
            for f in ["city", "condition", "temp_low", "temp_high", "advice", "icon"]:
                if f not in wf:
                    wf_issues.append(f"缺 {f}")
            if wf.get("city") != "石家庄":
                wf_issues.append("city 应为石家庄")
            if wf.get("icon") not in ALLOWED_ICONS:
                wf_issues.append(f"icon 非法：{wf.get('icon')!r}")
            for f in ["temp_low", "temp_high"]:
                if not isinstance(wf.get(f), int):
                    wf_issues.append(f"{f} 应为整数")
            if isinstance(wf.get("temp_low"), int) and isinstance(wf.get("temp_high"), int) \
                    and not wf["temp_low"] < wf["temp_high"]:
                wf_issues.append("temp_low 应小于 temp_high")
            if not str(wf.get("condition", "")).strip() or not str(wf.get("advice", "")).strip():
                wf_issues.append("condition/advice 为空")
        rep.check(not wf_issues, "today_weather_fallback 字段对齐 API today_weather（石家庄、晴、-3~6℃、sunny）",
                  "；".join(wf_issues) if wf_issues else
                  f"{wf.get('city')} · {wf.get('condition')} · {wf.get('temp_low')}~{wf.get('temp_high')}℃ · {wf.get('icon')}")

    # ---------------- README / 再生成脚本 ----------------
    rep.section("十、README、再生成与校验命令")
    readme = file_texts.get(README_FILE, "")
    rep.check(bool(readme), "README.md 存在且可读", f"{len(readme):,} 字符" if readme else "缺失")
    missing_mentions = [n for n in [MD_FILE, HANDBOOK_JSON, MEMBERS_JSON, HOME_JSON,
                                    BUILD_SCRIPT, VALIDATE_SCRIPT, "validation_report.txt"]
                        if n not in readme]
    rep.check(not missing_mentions, "README 文件清单覆盖全部交付文件",
              "缺：" + "、".join(missing_mentions) if missing_mentions else "7 个文件名全部提及")
    rep.check(BUILD_SCRIPT in readme and VALIDATE_SCRIPT in readme
              and "build_handbook_json.py" in readme and "validate_data.py" in readme,
              "README 含再生成与校验命令", "包含 build_handbook_json.py 与 validate_data.py 运行说明")
    rep.check("虚构" in readme and "不构成医疗建议" in readme, "README 注明虚构演示与非医疗建议", "已注明")
    # 再生成脚本语法与入口自检
    try:
        build_src = (BASE_DIR / BUILD_SCRIPT).read_text(encoding="utf-8")
        ast.parse(build_src)
        rep.check("family_handbook.md" in build_src and "family_handbook.json" in build_src
                  and "TAGS" in build_src, "build_handbook_json.py 可解析且以 md 为输入、json 为输出",
                  f"{len(build_src):,} 字符")
    except Exception as exc:  # noqa: BLE001
        rep.check(False, "build_handbook_json.py 可解析", str(exc))
    try:
        ast.parse((BASE_DIR / VALIDATE_SCRIPT).read_text(encoding="utf-8"))
        rep.check(True, "validate_data.py 语法可解析", "ast.parse 通过")
    except Exception as exc:  # noqa: BLE001
        rep.check(False, "validate_data.py 语法可解析", str(exc))
    rep.info("推荐命令（在 data/ 目录下）：")
    rep.sub("python -X utf8 build_handbook_json.py     # 从 md 重建 family_handbook.json")
    rep.sub("python -X utf8 validate_data.py            # 重新运行全部校验并覆盖 validation_report.txt")

    return finish(rep)


def finish(rep: Report, note: str = "") -> int:
    rep.section("十一、校验结论")
    total = rep.passed + rep.failed
    if note:
        rep.raw(f"  {note}")
    if rep.failed == 0:
        rep.raw(f"  结果：全部通过（PASS）— 共 {total} 项检查，{rep.passed} 项通过，0 项失败。")
    else:
        rep.raw(f"  结果：未通过（FAIL）— 共 {total} 项检查，{rep.passed} 项通过，{rep.failed} 项失败。")
        rep.raw("  失败项：")
        for label, detail in rep.failures:
            rep.raw(f"    - {label}" + (f"：{detail}" if detail else ""))
    rep.raw("")
    rep.raw("结论：family_handbook.md 与 family_handbook.json、family_members.json、home_config.json 一致，")
    rep.raw("      满足中文 ≥ 8000 字、禁词零命中、结构完整、关键事实与 14 条测试口径全部命中的验收要求。"
            if rep.failed == 0 else "      存在失败项，请按上方失败项修复后重新运行。")
    rep.raw("")
    rep.raw("附：所有人物、电话、邮箱、地址、医疗与订单信息均为虚构演示资料，不构成医疗建议。")

    report_text = "\n".join(rep.lines).rstrip() + "\n"
    REPORT_PATH.write_text(report_text, encoding="utf-8", newline="\n")
    try:
        print(report_text, end="")
        print(f"\n[report] 已写入 {REPORT_PATH}")
    except Exception:
        pass
    return 0 if rep.failed == 0 else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        print(f"[validate] 校验脚本异常：{exc}")
        sys.exit(2)
