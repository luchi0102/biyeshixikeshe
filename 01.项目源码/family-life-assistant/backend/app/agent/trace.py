"""工具执行轨迹记录器（CallbackHandler）。

前端“执行轨迹”来自这里：记录每次工具调用的参数、结果、状态与耗时。
同时，运行配置还会叠加 ConsoleCallbackHandler，把完整调用过程写入终端日志。
"""

from __future__ import annotations

import json
import re
import time
from typing import Any
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import BaseMessage
from langchain_core.tracers import ConsoleCallbackHandler

from app.agent.tools import TOOL_LABELS


class FamilyConsoleCallbackHandler(ConsoleCallbackHandler):
    """兼容 LangGraph 工具入参的 ConsoleCallbackHandler。

    课程踩坑：langchain-core 的 ConsoleCallbackHandler._on_tool_start 使用
    ``run.inputs["input"]``，但 LangGraph ToolNode 把参数按工具 kwargs 传入
    （如 {"city": "石家庄", "date_offset": 1}），会抛 KeyError('input')；
    同理 _on_tool_end 假定 outputs["output"]。这里仅重写两个展示钩子，
    仍继承 ConsoleCallbackHandler 的全部 LLM / Chain 日志能力。
    """

    @staticmethod
    def _short(value: Any, limit: int = 1400) -> str:
        if isinstance(value, str):
            text = value
        else:
            try:
                text = json.dumps(value, ensure_ascii=False, default=str)
            except Exception:
                text = str(value)
        return text if len(text) <= limit else text[:limit] + " …"

    def _on_tool_start(self, run: Any) -> None:
        crumbs = self.get_breadcrumbs(run)
        inputs = run.inputs or {}
        if isinstance(inputs, dict) and "input" in inputs and len(inputs) == 1:
            text = self._short(inputs["input"])
        else:
            text = self._short(inputs)
        self.function_callback(
            f"[tool/start] [{crumbs}] Entering Tool run with input:\n{text}"
        )

    def _on_tool_end(self, run: Any) -> None:
        crumbs = self.get_breadcrumbs(run)
        outputs = run.outputs or {}
        if isinstance(outputs, dict) and "output" in outputs:
            text = self._short(outputs["output"])
        elif isinstance(outputs, dict) and "return_value" in outputs:
            text = self._short(outputs["return_value"])
        else:
            text = self._short(outputs)
        self.function_callback(
            f"[tool/end] [{crumbs}] Exiting Tool run with output:\n{text}"
        )


def _message_text(value: Any) -> str:
    if isinstance(value, BaseMessage):
        content = value.content
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            return "".join(str(b.get("text", "")) if isinstance(b, dict) else str(b) for b in content)
        return str(content)
    if isinstance(value, str):
        return value
    try:
        return json.dumps(value, ensure_ascii=False)
    except Exception:
        return str(value)


def classify_status(name: str, result: str) -> str:
    text = (result or "").strip()
    if not text:
        return "success"
    if name == "send_reminder_email":
        return "success" if text.startswith("提醒发送成功") else "error"
    error_markers = ("失败", "错误", "异常", "未找到", "不可用", "超时", "Error", "Traceback")
    if any(marker in text[:240] for marker in error_markers):
        # 资料库的固定拒答、RAG fallback 属正常业务结果，不算工具错误
        if name == "search_family_handbook":
            try:
                data = json.loads(text)
                if data.get("fallback") or data.get("answer"):
                    return "error" if data.get("error") else "success"
            except Exception:
                pass
        if name in {"get_family_member", "get_member_email"}:
            return "error" if "未找到" in text else "success"
        if name == "get_weather":
            return "error" if "天气查询失败" in text else "success"
        if name == "get_upcoming_bills":
            return "error" if "读取失败" in text else "success"
        if name == "manage_memory":
            return "error" if "error" in text.lower() or "失败" in text else "success"
        if name == "search_memory":
            return "success"
    return "success"


class TraceRecorder(BaseCallbackHandler):
    """记录一次 agent 运行中的工具调用轨迹。"""

    def __init__(self) -> None:
        super().__init__()
        self._records: list[dict[str, Any]] = []
        self._by_run: dict[str, dict[str, Any]] = {}
        self._starts: dict[str, float] = {}

    def on_tool_start(
        self,
        serialized: dict[str, Any] | None,
        input_str: str,
        *,
        run_id: UUID | None = None,
        inputs: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        rid = str(run_id or id(inputs))
        name = str((serialized or {}).get("name") or kwargs.get("name") or "tool")
        args: Any = inputs
        if args is None:
            try:
                args = json.loads(input_str) if isinstance(input_str, str) else input_str
            except Exception:
                args = input_str
        record = {
            "name": name,
            "label": TOOL_LABELS.get(name, name),
            "arguments": args if isinstance(args, dict) else {"input": args},
            "result": "",
            "status": "running",
            "duration_ms": 0,
        }
        self._records.append(record)
        self._by_run[rid] = record
        self._starts[rid] = time.perf_counter()

    def on_tool_end(
        self,
        output: Any,
        *,
        run_id: UUID | None = None,
        **kwargs: Any,
    ) -> None:
        rid = str(run_id or "")
        record = self._by_run.get(rid)
        if record is None:
            return
        text = _message_text(output)
        record["result"] = text
        record["status"] = classify_status(record["name"], text)
        record["duration_ms"] = int((time.perf_counter() - self._starts.get(rid, time.perf_counter())) * 1000)
        record["_done"] = True

    def on_tool_error(
        self,
        error: BaseException,
        *,
        run_id: UUID | None = None,
        **kwargs: Any,
    ) -> None:
        rid = str(run_id or "")
        record = self._by_run.get(rid)
        if record is None:
            return
        record["result"] = f"工具执行异常：{type(error).__name__}: {str(error)[:220]}"
        record["status"] = "error"
        record["duration_ms"] = int((time.perf_counter() - self._starts.get(rid, time.perf_counter())) * 1000)
        record["_done"] = True

    def finalize(self) -> list[dict[str, Any]]:
        """返回清理后的轨迹；未结束的记录（理论上不会发生）标为 error。"""
        out: list[dict[str, Any]] = []
        for rec in self._records:
            item = {k: v for k, v in rec.items() if not k.startswith("_")}
            if rec.get("status") == "running":
                item["status"] = "error"
                item["result"] = item.get("result") or "工具未正常返回"
            out.append(item)
        return out
