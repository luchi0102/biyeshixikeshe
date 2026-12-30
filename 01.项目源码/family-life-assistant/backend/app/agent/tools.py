"""智能体工具集：日期、天气、账单、联系人、邮件、RAG、长期记忆。

所有工具都返回明确的可读文本（RAG 返回 JSON），供模型判断执行结果；异常不抛出
到图外，而是转换成“失败信息”返回给模型，由模型向用户如实说明。
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from langchain_core.tools import BaseTool, tool

from app.config import Settings
from app.rag.service import RAGService, RAGUnavailableError
from app.services.bills import format_upcoming_text
from app.services.email_service import EmailService
from app.services.family import FamilyDirectory
from app.services.weather import WeatherService

logger = logging.getLogger(__name__)

WEEKDAY_CN = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]

TOOL_LABELS: dict[str, str] = {
    "get_today": "日期时间",
    "get_weather": "天气查询",
    "get_upcoming_bills": "缴费日历",
    "get_family_member": "家庭成员",
    "get_member_email": "成员邮箱",
    "send_reminder_email": "提醒邮件",
    "search_family_handbook": "资料库检索",
    "manage_memory": "写入长期画像",
    "search_memory": "检索长期画像",
}


def build_family_tools(
    settings: Settings,
    family: FamilyDirectory,
    weather: WeatherService,
    email: EmailService,
    rag: RAGService,
) -> list[BaseTool]:
    """构建与成员无关的通用工具（RAG / 天气 / 日期 / 通讯录 / 邮件）。"""

    @tool("get_today", description="获取当前日期、星期和时间（Asia/Shanghai），用于回答今天几号、星期几、现在几点，以及计算还有几天缴费。无需参数。")
    def get_today() -> str:
        now = datetime.now(ZoneInfo(settings.timezone))
        tomorrow = now.date().fromordinal(now.date().toordinal() + 1)
        day_after = now.date().fromordinal(now.date().toordinal() + 2)
        return (
            f"现在是 {now.year} 年 {now.month} 月 {now.day} 日，{WEEKDAY_CN[now.weekday()]}，"
            f"{now.strftime('%H:%M')}（{settings.timezone}）。\n"
            f"明天是 {tomorrow.month} 月 {tomorrow.day} 日（{WEEKDAY_CN[tomorrow.weekday()]}），"
            f"后天是 {day_after.month} 月 {day_after.day} 日（{WEEKDAY_CN[day_after.weekday()]}）。"
        )

    @tool(
        "get_weather",
        description=(
            "查询指定城市的天气，并给出是否带伞、是否适合晒被子的建议。"
            "参数 city 为城市名（默认石家庄）；date_offset：0=今天，1=明天，2=后天，3=大后天（默认 0）。"
            "用户说“明天要不要带伞”“适不适合晒被子”时调用。"
        ),
    )
    def get_weather(city: str = "石家庄", date_offset: int = 0) -> str:
        try:
            data = weather.get_weather(city or "石家庄", date_offset)
            return WeatherService.format_tool_text(data)
        except Exception as exc:  # noqa: BLE001
            logger.warning("get_weather 失败：%s", exc)
            return f"天气查询失败：{type(exc).__name__}: {str(exc)[:160]}。可以稍后再试，或换一个城市名。"

    @tool(
        "get_upcoming_bills",
        description=(
            "查询今天起未来若干天内的待缴账单和家庭日程（水费、电费、燃气费、物业费、学校餐费、手机/宽带、复诊、家长会、旅行等），"
            "并返回每项还有几天到期。适合回答“这个月还有哪些账单要交”“还有几天交水电费”。参数 days 默认 45。"
        ),
    )
    def get_upcoming_bills(days: int = 45) -> str:
        try:
            return format_upcoming_text(settings, days=days)
        except Exception as exc:  # noqa: BLE001
            logger.warning("get_upcoming_bills 失败：%s", exc)
            return f"账单日历读取失败：{type(exc).__name__}: {str(exc)[:160]}"

    @tool(
        "get_family_member",
        description=(
            "查询家庭成员信息（姓名、称呼、生日、年龄、职业、电话、邮箱、备注）。"
            "参数 member 填称呼或姓名（爸爸/妈妈/孩子/小雨/爷爷/奶奶/姑姑）；留空或填 all 返回全部成员。"
        ),
    )
    def get_family_member(member: str = "") -> str:
        return family.describe_member(member)

    @tool(
        "get_member_email",
        description=(
            "查询家庭成员的邮箱地址。参数 member 填称呼或姓名（爸爸/妈妈/孩子/小雨/爷爷/奶奶/姑姑）；"
            "留空或填 all 返回全部邮箱。发送提醒邮件前先用本工具拿到准确邮箱。"
        ),
    )
    def get_member_email(member: str = "") -> str:
        return family.email_for(member)

    @tool(
        "send_reminder_email",
        description=(
            "通过 QQ 邮箱 SMTP（smtp.qq.com:465，SMTP_SSL）向家庭成员发送提醒邮件。"
            "参数 to 必须是邮箱地址（先调用 get_member_email 获取）；subject 为主题；body 为正文。"
            "成功返回以“提醒发送成功”开头的确认；失败返回以“提醒发送失败”开头的错误信息。默认 EMAIL_MODE=dry_run 时只演练不真实投递。"
        ),
    )
    def send_reminder_email(to: str, subject: str, body: str) -> str:
        result = email.send_reminder_email(to=to, subject=subject, body=body)
        return result.message

    @tool(
        "search_family_handbook",
        description=(
            "检索“张先生一家”的家庭私有资料库（《家庭生活手册》）并生成有依据的回答。"
            "适用于成员信息、用药与过敏、缴费、家电保修、学校与兴趣班、旅行计划、菜谱、家庭规则、安全应急、WiFi 等家庭资料问题。"
            "返回 JSON：answer 为回答（或固定拒答“家庭资料库中没有相关内容”），sources 为引用片段，fallback 表示是否无相关内容。"
            "涉及家庭资料的事实问题必须先调用本工具，不得凭记忆编造。"
        ),
    )
    def search_family_handbook(question: str) -> str:
        try:
            payload = rag.ask_for_tool(question)
            return json.dumps(payload, ensure_ascii=False)
        except RAGUnavailableError as exc:
            logger.warning("search_family_handbook RAG 不可用：%s", exc)
            return json.dumps(
                {
                    "answer": "家庭资料库检索暂时不可用，请稍后再试。",
                    "grounded": False,
                    "fallback": False,
                    "sources": [],
                    "error": str(exc),
                },
                ensure_ascii=False,
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("search_family_handbook 异常")
            return json.dumps(
                {
                    "answer": "家庭资料库检索暂时不可用，请稍后再试。",
                    "grounded": False,
                    "fallback": False,
                    "sources": [],
                    "error": f"{type(exc).__name__}: {str(exc)[:160]}",
                },
                ensure_ascii=False,
            )

    return [
        get_today,
        get_weather,
        get_upcoming_bills,
        get_family_member,
        get_member_email,
        send_reminder_email,
        search_family_handbook,
    ]


def build_tool_meta() -> list[dict[str, str]]:
    descriptions = {
        "get_today": "获取当前日期、星期与时间，用于计算还有几天缴费。",
        "get_weather": "查询城市天气与带伞/晒被子建议（Open-Meteo，可回退演示数据）。",
        "get_upcoming_bills": "从规则计算未来待缴账单与家庭日程，返回剩余天数。",
        "get_family_member": "按称呼查询家庭成员资料与联系电话。",
        "get_member_email": "按称呼查询家庭成员邮箱，发邮件前必须先调用。",
        "send_reminder_email": "通过 QQ 邮箱 SMTP_SSL 发送提醒邮件；默认演练模式。",
        "search_family_handbook": "RAG：bge-base-zh-v1.5 粗召回 k=20 → bge-reranker-v2-m3 精排 top_n=5。",
        "manage_memory": "langmem 工具：向当前成员 namespace 写入长期画像。",
        "search_memory": "langmem 工具：按语义检索当前成员的长期画像。",
    }
    return [
        {"name": name, "label": TOOL_LABELS[name], "description": descriptions[name]}
        for name in TOOL_LABELS
    ]
