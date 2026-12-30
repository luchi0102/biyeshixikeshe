"""MCP 扩展验证：fastmcp Client + langchain.mcp.MCPAdapter → create_agent + ainvoke。

课程要求的关键点：
1. `MCPAdapter.list_tools()` 是异步方法，必须在 async 函数中 `await`；
2. 入口通过 `asyncio.run(main())` 调用；
3. MCP 工具本身是异步工具，Agent 必须使用 `ainvoke`（不能用 invoke）。

运行：
    python backend/scripts/mcp_weather_demo.py
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from _bootstrap import PROJECT_ROOT, BACKEND_DIR  # noqa: F401

from langchain.agents import create_agent
from langchain.mcp import MCPAdapter
from langchain_core.messages import HumanMessage

from app.config import get_settings
from app.llm import build_chat_model

MCP_SYSTEM_PROMPT = """你是“拾光家”家庭生活小助手，当前服务对象是爸爸 张明远（member_id=dad）。
你可以使用外部 MCP 天气工具 get_weather 查询天气。请根据工具返回回答用户，并明确给出带伞与晾晒建议。
不要编造天气数据；工具失败时如实说明。"""


async def main() -> int:
    settings = get_settings()
    server_script = Path(settings.resolve(settings.mcp_weather_script))
    if not server_script.exists():
        server_script = BACKEND_DIR / "mcp_weather_server.py"
    print(f"[1/4] 启动 MCP 服务（stdio）：{server_script}")
    adapter = MCPAdapter(server_script)
    async with adapter:
        tools = await adapter.list_tools()  # 关键：list_tools 是异步方法，必须 await
        print(f"[2/4] 发现 {len(tools)} 个 MCP 工具：{[t.name for t in tools]}")
        weather_tools = [t for t in tools if "get_weather" in t.name]
        if not weather_tools:
            print("未发现 get_weather 工具", file=sys.stderr)
            return 1
        # 若 MCP 服务给工具加了前缀，统一成 get_weather，便于脚本模型发出同名 tool_call；
        # 真实 LLM 会按实际工具名调用，无需此步。
        for t in weather_tools:
            if "get_weather" in t.name and t.name != "get_weather":
                t.name = "get_weather"

        llm = build_chat_model(settings)
        agent = create_agent(
            model=llm,
            tools=weather_tools,
            system_prompt=MCP_SYSTEM_PROMPT,
            name="shiguang_mcp_weather_demo",
        )
        question = "明天石家庄天气怎么样？要不要带伞？"
        print(f"[3/4] 调用异步 Agent（ainvoke）：{question}")
        result = await agent.ainvoke({"messages": [HumanMessage(content=question)]})
        answer = result["messages"][-1].content
        if isinstance(answer, list):
            answer = "".join(str(x.get("text", "")) if isinstance(x, dict) else str(x) for x in answer)
        print("[4/4] MCP Agent 回答：\n" + str(answer))
        # 记录到证据文件
        evidence = PROJECT_ROOT / "docs/evidence/mcp_weather_demo.txt"
        evidence.parent.mkdir(parents=True, exist_ok=True)
        evidence.write_text(
            "MCPAdapter.list_tools() → await → create_agent → await agent.ainvoke\n"
            f"tools: {[t.name for t in tools]}\nquestion: {question}\nanswer:\n{answer}\n",
            encoding="utf-8",
        )
        return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
