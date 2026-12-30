"""外部 MCP 天气服务（fastmcp），供 `langchain.mcp.MCPAdapter` 以 stdio 方式接入。

独立运行（可选）：
    python backend/mcp_weather_server.py
由 MCPAdapter 启动时不需要手动运行，适配器会把本脚本作为 stdio 服务子进程拉起。
"""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastmcp import FastMCP

from app.config import get_settings
from app.services.weather import WeatherService

mcp = FastMCP(
    name="shiguang-weather-mcp",
    instructions="拾光家外部天气服务：提供城市天气预报与带伞 / 晾晒建议。",
)


@mcp.tool
def get_weather(city: str = "石家庄", date_offset: int = 0) -> str:
    """查询城市天气并给出是否带伞、是否适合晒被子的建议。

    Args:
        city: 城市名，例如 石家庄、北京、西双版纳。
        date_offset: 0=今天，1=明天，2=后天，3=大后天。
    """
    service = WeatherService(get_settings())
    data = service.get_weather(city, date_offset)
    return WeatherService.format_tool_text(data)


if __name__ == "__main__":
    mcp.run(show_banner=False)
