"""日志追踪演示：开启 ConsoleCallbackHandler，打印 agent 的模型 / 工具 / 图执行过程。

运行并保存证据（PowerShell）：
    cmd /c "set PYTHONIOENCODING=utf-8&& python backend\\scripts\\demo_callback_log.py > docs\\evidence\\callback_trace.log 2>&1"
"""

from __future__ import annotations

import sys
import uuid

from _bootstrap import PROJECT_ROOT  # noqa: F401

from app.agent.runtime import AppState
from app.config import get_settings


def main() -> int:
    settings = get_settings().model_copy(
        update={"callback_logging": True, "weather_mode": "mock"}
    )
    state = AppState(settings)
    state.initialize()
    try:
        thread = "trace-demo-" + uuid.uuid4().hex[:8]
        result = state.chat("明天石家庄天气怎么样？要不要带伞？", "dad", thread)
        print("\n" + "=" * 70)
        print("最终回答：")
        print(result["answer"])
        print("工具轨迹：", [(c["name"], c["status"], c["duration_ms"]) for c in result["tool_calls"]])
        print("=" * 70)
    finally:
        state.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
