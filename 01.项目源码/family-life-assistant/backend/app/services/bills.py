"""家庭缴费与日程日历：从 home_config.json 的规则计算下一次到期日。"""

from __future__ import annotations

import calendar
import json
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from app.config import Settings

WEEKDAYS = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}
WEEKDAY_CN = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
QUARTER_NAMES = {1: "第一季度", 2: "第二季度", 3: "第三季度", 4: "第四季度"}
# home_config 中部分规则没有写金额，这里补全已知的固定金额（仅用于展示）
KNOWN_AMOUNTS = {"school-meal": "300.00"}
BILL_IDS = {
    "water-bill",
    "electricity-bill",
    "gas-bill",
    "property-parking-fee",
    "phone-plan",
    "broadband",
    "school-meal",
}


def _last_weekday(year: int, month: int, weekday: int) -> date:
    last_day = calendar.monthrange(year, month)[1]
    d = date(year, month, last_day)
    offset = (d.weekday() - weekday) % 7
    return d - timedelta(days=offset)


def _first_weekday(year: int, month: int, weekday: int) -> date:
    d = date(year, month, 1)
    offset = (weekday - d.weekday()) % 7
    return d + timedelta(days=offset)


def _month_add(year: int, month: int, delta: int) -> tuple[int, int]:
    idx = (year * 12 + (month - 1)) + delta
    return idx // 12, idx % 12 + 1


def _next_monthly(day: int, today: date) -> date:
    year, month = today.year, today.month
    for _ in range(3):
        try:
            candidate = date(year, month, min(day, calendar.monthrange(year, month)[1]))
        except ValueError:
            candidate = None
        if candidate and candidate >= today:
            return candidate
        year, month = _month_add(year, month, 1)
    return today + timedelta(days=30)


def _next_quarter(months: list[int], day: int, today: date) -> date:
    year, month = today.year, today.month
    for _ in range(8):
        if month in months:
            try:
                candidate = date(year, month, min(day, calendar.monthrange(year, month)[1]))
            except ValueError:
                candidate = None
            if candidate and candidate >= today:
                return candidate
        year, month = _month_add(year, month, 1)
    return today + timedelta(days=90)


def _next_weekday_rule(freq: str, weekday: int, today: date) -> date:
    year, month = today.year, today.month
    for _ in range(3):
        if freq == "monthly_last_weekday":
            candidate = _last_weekday(year, month, weekday)
        else:
            candidate = _first_weekday(year, month, weekday)
        if candidate >= today:
            return candidate
        year, month = _month_add(year, month, 1)
    return today + timedelta(days=30)


def _next_yearly(month: int, day: int, today: date) -> date:
    for year in (today.year, today.year + 1):
        try:
            candidate = date(year, month, min(day, calendar.monthrange(year, month)[1]))
        except ValueError:
            continue
        if candidate >= today:
            return candidate
    return date(today.year + 1, month, min(day, 28))


def _next_occurrence(rule: dict[str, Any], today: date) -> date | None:
    if rule.get("date"):
        try:
            return date.fromisoformat(str(rule["date"])[:10])
        except ValueError:
            return None
    sched = rule.get("schedule") or {}
    freq = sched.get("frequency")
    if freq == "monthly":
        return _next_monthly(int(sched.get("day", 1)), today)
    if freq == "quarterly":
        return _next_quarter([int(x) for x in sched.get("months", [1, 4, 7, 10])], int(sched.get("day", 1)), today)
    if freq in {"monthly_last_weekday", "monthly_first_weekday"}:
        return _next_weekday_rule(freq, WEEKDAYS[sched.get("weekday", "sunday")], today)
    if freq == "yearly":
        return _next_yearly(int(sched.get("month", 1)), int(sched.get("day", 1)), today)
    return None


def _format_title(rule: dict[str, Any], target: date) -> str:
    template = rule.get("title_template")
    if template:
        q = (target.month - 1) // 3 + 1
        try:
            return template.format(year=target.year, quarter=q, quarter_name=QUARTER_NAMES[q])
        except Exception:
            pass
    return str(rule.get("title") or rule.get("id") or "家庭事项")


def _date_label(d: date) -> str:
    return f"{d.month}月{d.day}日"


def get_upcoming_events(
    settings: Settings, *, today: date | None = None, days: int = 45
) -> list[dict[str, Any]]:
    """计算今天起 ``days`` 天内的缴费与家庭日程，按日期排序。"""
    raw = json.loads(settings.home_config_file.read_text(encoding="utf-8"))
    rules = raw.get("upcoming_rules") or []
    if today is None:
        today = datetime.now(ZoneInfo(settings.timezone)).date()
    try:
        days = max(1, min(int(days), 366))
    except Exception:
        days = 45
    end = today + timedelta(days=days)
    events: list[dict[str, Any]] = []
    for rule in rules:
        target = _next_occurrence(rule, today)
        if target is None or target < today or target > end:
            continue
        rid = str(rule.get("id", ""))
        amount = rule.get("amount") or KNOWN_AMOUNTS.get(rid)
        time_text = rule.get("time") or ""
        kind = "bill" if rid in BILL_IDS else "event"
        days_left = (target - today).days
        events.append(
            {
                "id": rid,
                "date": target.isoformat(),
                "date_label": _date_label(target),
                "weekday": WEEKDAY_CN[target.weekday()],
                "time": time_text,
                "title": _format_title(rule, target),
                "tag": rule.get("tag") or "家庭",
                "amount": str(amount) if amount is not None else None,
                "days_left": days_left,
                "urgency": "soon" if days_left <= 7 else "normal",
                "kind": kind,
                "member_id": rule.get("member_id"),
                "note": rule.get("note") or "",
                "rule": rule.get("rule") or "",
            }
        )
    events.sort(key=lambda e: (e["date"], 0 if e["kind"] == "bill" else 1, e["time"], e["title"]))
    return events


def home_upcoming(settings: Settings, *, today: date | None = None, limit: int = 5) -> list[dict[str, Any]]:
    """首页展示：优先本周/待缴，再展示近期日程；返回契约字段。"""
    events = get_upcoming_events(settings, today=today, days=45)
    if today is None:
        today = datetime.now(ZoneInfo(settings.timezone)).date()
    # 先取 10 天内的事项；不足 limit 再补 45 天内事项
    near = [e for e in events if e["days_left"] <= 14]
    picked = near[:limit]
    if len(picked) < limit:
        ids = {e["id"] for e in picked}
        for e in events:
            if e["id"] not in ids:
                picked.append(e)
            if len(picked) >= limit:
                break
    picked.sort(key=lambda e: (e["date"], 0 if e["kind"] == "bill" else 1, e["time"]))
    result: list[dict[str, Any]] = []
    for e in picked:
        result.append(
            {
                "date": e["date"],
                "date_label": e["date_label"],
                "weekday": e["weekday"],
                "time": e["time"],
                "title": e["title"],
                "amount": e["amount"],
                "days_left": e["days_left"],
                "tag": e["tag"],
                "urgency": e["urgency"],
                "kind": e["kind"],
            }
        )
    return result


def bills_due_soon(settings: Settings, *, today: date | None = None, within_days: int = 7) -> int:
    events = get_upcoming_events(settings, today=today, days=within_days)
    return sum(1 for e in events if e["kind"] == "bill")


def format_upcoming_text(settings: Settings, *, today: date | None = None, days: int = 45) -> str:
    """get_upcoming_bills 工具返回文本（也用于测试断言）。"""
    if today is None:
        today = datetime.now(ZoneInfo(settings.timezone)).date()
    events = get_upcoming_events(settings, today=today, days=days)
    bills = [e for e in events if e["kind"] == "bill"]
    other = [e for e in events if e["kind"] != "bill"]
    this_month_bills = [e for e in bills if date.fromisoformat(e["date"]).month == today.month]
    lines: list[str] = [
        f"今天是 {today.year} 年 {today.month} 月 {today.day} 日（{WEEKDAY_CN[today.weekday()]}）。"
    ]
    if not this_month_bills:
        lines.append("本月剩余固定缴费：无（本月各缴费截止日均已过）。")
    else:
        lines.append("本月剩余固定缴费：" + "；".join(f"{e['date_label']} {e['title']}" for e in this_month_bills) + "。")

    lines.append(f"\n接下来 {days} 天内的待缴账单（共 {len(bills)} 项）：")
    if bills:
        for i, e in enumerate(bills, 1):
            amount = f" · {e['amount']} 元" if e["amount"] else ""
            lines.append(f"{i}. {e['date_label']}（{e['weekday']}）· {e['title']}{amount} · 还有 {e['days_left']} 天")
    else:
        lines.append("无。")

    # 直接回答“还有几天交水电费”
    water = next((e for e in bills if e["id"] == "water-bill"), None)
    elec = next((e for e in bills if e["id"] == "electricity-bill"), None)
    gas = next((e for e in bills if e["id"] == "gas-bill"), None)
    if water or elec or gas:
        parts = []
        if water:
            parts.append(f"水费 {water['date_label']} 前（还有 {water['days_left']} 天）")
        if elec:
            parts.append(f"电费 {elec['date_label']} 前（还有 {elec['days_left']} 天）")
        if gas:
            parts.append(f"燃气费 {gas['date_label']} 前（还有 {gas['days_left']} 天）")
        lines.append("\n水电燃气：" + "；".join(parts) + "。")

    if other:
        lines.append("\n近期家庭日程：")
        for i, e in enumerate(other[:6], 1):
            time_text = f" {e['time']}" if e["time"] else ""
            lines.append(f"{i}. {e['date_label']}（{e['weekday']}）{time_text} · {e['title']} · 还有 {e['days_left']} 天")
    return "\n".join(lines)
