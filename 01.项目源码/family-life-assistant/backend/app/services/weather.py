"""天气服务：Open-Meteo 实时预报（免 Key），失败自动回退确定性演示数据。"""

from __future__ import annotations

import logging
import time
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from app.config import Settings

logger = logging.getLogger(__name__)

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

# WMO 天气代码 → (中文描述, 前端图标)
_WMO: dict[int, tuple[str, str]] = {
    0: ("晴", "sunny"),
    1: ("晴间多云", "sunny"),
    2: ("多云", "cloudy"),
    3: ("阴", "cloudy"),
    45: ("雾", "cloudy"),
    48: ("雾凇", "cloudy"),
    51: ("毛毛雨", "rain"),
    53: ("毛毛雨", "rain"),
    55: ("毛毛雨", "rain"),
    56: ("冻毛毛雨", "rain"),
    57: ("冻毛毛雨", "rain"),
    61: ("小雨", "rain"),
    63: ("中雨", "rain"),
    65: ("大雨", "rain"),
    66: ("冻雨", "rain"),
    67: ("冻雨", "rain"),
    71: ("小雪", "snow"),
    73: ("中雪", "snow"),
    75: ("大雪", "snow"),
    77: ("雪粒", "snow"),
    80: ("阵雨", "rain"),
    81: ("阵雨", "rain"),
    82: ("强阵雨", "rain"),
    85: ("阵雪", "snow"),
    86: ("强阵雪", "snow"),
    95: ("雷阵雨", "rain"),
    96: ("雷阵雨伴冰雹", "rain"),
    99: ("雷阵雨伴冰雹", "rain"),
}

_RAIN_OR_SNOW = {51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 71, 73, 75, 77, 80, 81, 82, 85, 86, 95, 96, 99}

# 离线演示数据（与 2026-12-29 石家庄的真实 Open-Meteo 预报同构；相对日期排列）
_MOCK_DAYS: list[dict[str, Any]] = [
    {"code": 0, "low": -6.0, "high": 5.5, "precip": 0, "wind": "西北风 2 级"},
    {"code": 61, "low": 1.0, "high": 7.0, "precip": 65, "wind": "东南风 2 级"},
    {"code": 63, "low": 0.0, "high": 5.0, "precip": 80, "wind": "东北风 3 级"},
    {"code": 3, "low": -2.0, "high": 5.0, "precip": 20, "wind": "北风 2 级"},
    {"code": 0, "low": -3.0, "high": 6.0, "precip": 0, "wind": "西北风 2 级"},
    {"code": 0, "low": -4.0, "high": 7.0, "precip": 0, "wind": "西南风 2 级"},
    {"code": 2, "low": -1.0, "high": 6.0, "precip": 10, "wind": "南风 2 级"},
]

_WEEKDAY_CN = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]

# 常用城市坐标缓存：省去每次地理编码的网络往返（Open-Meteo 官方坐标）
_KNOWN_COORDS: dict[str, tuple[float, float]] = {
    "石家庄": (38.04139, 114.47861),
    "北京": (39.9042, 116.4074),
    "天津": (39.3434, 117.3616),
    "上海": (31.2304, 121.4737),
    "广州": (23.1291, 113.2644),
    "深圳": (22.5431, 114.0579),
    "杭州": (30.2741, 120.1551),
    "成都": (30.5728, 104.0668),
    "重庆": (29.563, 106.5516),
    "西安": (34.3416, 108.9398),
    "武汉": (30.5928, 114.3055),
    "南京": (32.0603, 118.7969),
    "郑州": (34.7466, 113.6254),
    "济南": (36.6512, 117.1201),
    "太原": (37.8706, 112.5489),
    "保定": (38.874, 115.4646),
    "唐山": (39.6305, 118.1802),
    "秦皇岛": (39.9354, 119.5996),
    "三亚": (18.2528, 109.5119),
    "西双版纳": (22.0017, 100.7979),
    "昆明": (25.0389, 102.7183),
    "哈尔滨": (45.8038, 126.5349),
    "厦门": (24.4798, 118.0894),
    "青岛": (36.0671, 120.3826),
}


def _relative_label(offset: int) -> str:
    return {0: "今天", 1: "明天", 2: "后天", 3: "大后天"}.get(offset, f"{offset} 天后")


def _advice(label: str, condition: str, low: float, high: float, precip: int, umbrella: bool) -> str:
    if umbrella:
        return f"{label}有{condition}，降水概率约 {precip}%，出门记得带伞，注意路面湿滑。"
    if high - low >= 9:
        return f"{label}{condition}，气温 {low:g}℃～{high:g}℃，昼夜温差较大，早晚注意添衣。"
    return f"{label}{condition}，气温 {low:g}℃～{high:g}℃，体感较舒适，适合安排日常出行。"


def _short_advice(condition: str, low: float, high: float, precip: int, umbrella: bool) -> str:
    if umbrella:
        return "有雨，出门记得带伞"
    if low <= 0:
        return "早晚偏冷，出门加一件厚外套"
    if high >= 30:
        return "天气偏热，注意防晒补水"
    return "天气平稳，适合出门走走"


class WeatherService:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._cache: dict[str, tuple[float, dict[str, Any]]] = {}
        self._geo_cache: dict[str, tuple[float, float]] = {}

    def now(self) -> datetime:
        return datetime.now(ZoneInfo(self.settings.timezone))

    def _normalize_city(self, city: str) -> str:
        c = (city or "石家庄").strip()
        c = c.replace("市", "") if len(c) > 2 else c
        return c or "石家庄"

    def _geocode(self, city: str) -> tuple[float, float]:
        if city in self._geo_cache:
            return self._geo_cache[city]
        if city in _KNOWN_COORDS:
            self._geo_cache[city] = _KNOWN_COORDS[city]
            return self._geo_cache[city]
        try:
            with httpx.Client(timeout=self.settings.weather_timeout, trust_env=True) as client:
                r = client.get(
                    GEOCODE_URL,
                    params={"name": city, "count": 1, "language": "zh", "format": "json"},
                )
                r.raise_for_status()
                results = (r.json() or {}).get("results") or []
                if not results:
                    raise ValueError(f"未找到城市：{city}")
                item = results[0]
                coords = (float(item["latitude"]), float(item["longitude"]))
                self._geo_cache[city] = coords
                return coords
        except Exception as exc:  # noqa: BLE001
            if city == "石家庄":
                # 兜底坐标，保证演示时天气服务仍可用
                self._geo_cache[city] = (38.04139, 114.47861)
                logger.warning("天气地理编码失败，使用石家庄兜底坐标：%s", exc)
                return self._geo_cache[city]
            raise

    def _build_result(
        self,
        city: str,
        target: date,
        offset: int,
        code: int,
        low: float,
        high: float,
        precip: int,
        wind: str,
        source: str,
    ) -> dict[str, Any]:
        condition, icon = _WMO.get(int(code), ("多云", "cloudy"))
        umbrella = bool(int(precip) >= 35 or int(code) in _RAIN_OR_SNOW)
        suitable_for_quilt = bool(icon in {"sunny", "cloudy"} and int(precip) < 25 and int(code) not in _RAIN_OR_SNOW)
        label = _relative_label(offset)
        today = self.now().date()
        actual_offset = (target - today).days
        result: dict[str, Any] = {
            "city": city,
            "date": target.isoformat(),
            "date_label": f"{target.month}月{target.day}日",
            "weekday": _WEEKDAY_CN[target.weekday()],
            "offset": offset,
            "relative_label": label,
            "condition": condition,
            "icon": icon,
            "temp_low": round(float(low), 1),
            "temp_high": round(float(high), 1),
            "precipitation_probability": int(precip),
            "wind": wind,
            "umbrella": umbrella,
            "suitable_for_quilt": suitable_for_quilt,
            "advice": _advice(label, condition, float(low), float(high), int(precip), umbrella),
            "short_advice": _short_advice(condition, float(low), float(high), int(precip), umbrella),
            "source": source,
        }
        if offset != actual_offset:
            # 非 0..6 的日期或跨天缓存，保持标签语义正确
            result["relative_label"] = f"{target.month}月{target.day}日"
        return result

    def _mock_weather(self, city: str, offset: int, source: str = "离线演示数据（mock）") -> dict[str, Any]:
        today = self.now().date()
        target = today + timedelta(days=offset)
        base = _MOCK_DAYS[offset % len(_MOCK_DAYS)]
        return self._build_result(
            city, target, offset, base["code"], base["low"], base["high"], base["precip"], base["wind"], source
        )

    def _open_meteo_weather(self, city: str, offset: int) -> dict[str, Any]:
        today = self.now().date()
        target = today + timedelta(days=offset)
        lat, lon = self._geocode(city)
        with httpx.Client(timeout=self.settings.weather_timeout, trust_env=True) as client:
            r = client.get(
                FORECAST_URL,
                params={
                    "latitude": lat,
                    "longitude": lon,
                    "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                    "timezone": self.settings.timezone,
                    "forecast_days": 8,
                },
            )
            r.raise_for_status()
            daily = (r.json() or {}).get("daily") or {}
        times = daily.get("time") or []
        if target.isoformat() not in times:
            raise ValueError("Open-Meteo 未返回目标日期预报")
        i = times.index(target.isoformat())
        code = int((daily.get("weather_code") or [2])[i] or 2)
        low = float((daily.get("temperature_2m_min") or [0])[i])
        high = float((daily.get("temperature_2m_max") or [0])[i])
        precip = int((daily.get("precipitation_probability_max") or [0])[i] or 0)
        # 每日风况不在 daily 请求里，使用一个温和的保守描述
        wind = "微风（约 2 级）"
        return self._build_result(city, target, offset, code, low, high, precip, wind, "Open-Meteo 实时预报")

    def get_weather(self, city: str = "石家庄", date_offset: int = 0) -> dict[str, Any]:
        """获取指定城市、偏移天数的天气。失败时自动回退 mock。"""
        city = self._normalize_city(city)
        try:
            offset = int(date_offset)
        except Exception:
            offset = 0
        offset = max(0, min(offset, 7))
        key = f"{city}|{offset}|{self.now().date().isoformat()}|{self.settings.weather_mode}"
        cached = self._cache.get(key)
        if cached and time.monotonic() - cached[0] < self.settings.weather_cache_seconds:
            return cached[1]

        mode = self.settings.weather_mode
        result: dict[str, Any]
        if mode == "mock":
            result = self._mock_weather(city, offset)
        else:
            # 原生 get_weather 使用 Open-Meteo；MCP 天气的独立接入验证见 backend/scripts/mcp_weather_demo.py
            try:
                result = self._open_meteo_weather(city, offset)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Open-Meteo 天气查询失败，回退离线演示数据：%s", exc)
                result = self._mock_weather(city, offset, source="离线演示数据（Open-Meteo 暂不可用，已回退）")
        self._cache[key] = (time.monotonic(), result)
        return result

    @staticmethod
    def format_tool_text(data: dict[str, Any]) -> str:
        """把天气结果整理为工具返回文本，明确回答带伞与晒被子。"""
        umbrella_text = "建议带伞" if data["umbrella"] else "不需要带伞"
        quilt_text = "适合晒被子" if data["suitable_for_quilt"] else "不太适合晒被子"
        return "\n".join(
            [
                f"{data['city']} · {data['date_label']}（{data['weekday']}）天气",
                f"- 天气：{data['condition']}，{data['temp_low']:g}℃～{data['temp_high']:g}℃；降水概率 {data['precipitation_probability']}%；{data['wind']}",
                f"- 带伞建议：{umbrella_text}（{data['advice']}）",
                f"- 晾晒建议：{quilt_text}。",
                f"- 数据来源：{data['source']}",
            ]
        )
