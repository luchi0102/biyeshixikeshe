"""智能体运行时：create_agent、langmem 长记忆工具、checkpointer 会话与 API 聚合。"""

from __future__ import annotations

import json
import logging
import re
import time
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langmem import create_manage_memory_tool, create_search_memory_tool

from app.agent.prompts import build_agent_system_prompt
from app.agent.tools import TOOL_LABELS, build_family_tools, build_tool_meta
from app.agent.trace import FamilyConsoleCallbackHandler, TraceRecorder, classify_status
from app.config import Settings
from app.db import database_health
from app.guard import detect_injection
from app.llm import LLMConfigurationError, build_chat_model
from app.persistence import Persistence, profile_namespace
from app.rag.embeddings import LazyHuggingFaceEmbeddings
from app.rag.reranker import LazyBGEReranker
from app.rag.service import RAGService
from app.rag.vector_store import RAGVectorStoreManager
from app.services.bills import bills_due_soon, home_upcoming
from app.services.email_service import EmailService
from app.services.family import FamilyDirectory, MemberNotFoundError
from app.services.weather import WeatherService

logger = logging.getLogger(__name__)

WEEKDAY_CN = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]
WEEKDAY_KEYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]

MANAGE_MEMORY_INSTRUCTIONS = """只记录当前成员的**长期、稳定画像**：饮食偏好、过敏史、固定作息、长期爱好、重要纪念日等。
不要记录一次性安排（如“今天下午去接孩子”）、天气、临时心情或普通闲聊。
用简洁的第三人称陈述，例如“爸爸不吃辣，偏爱清淡家常菜”。一次只记录一条事实，避免重复。"""
SEARCH_MEMORY_INSTRUCTIONS = """根据 query 语义检索当前成员的长期画像，返回最相关的记忆条目。若没有相关条目，直接说明未找到。"""
CONSOLE_HANDLER_NOTE = "ConsoleCallbackHandler：完整输出 agent 的模型 / 工具 / 链路日志（打破黑箱）"


class ChatUnavailableError(RuntimeError):
    """智能体不可用（未配置模型、依赖异常等）。"""


def _text(message: BaseMessage) -> str:
    content = message.content
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(str(b.get("text", "")) if isinstance(b, dict) else str(b) for b in content)
    return str(content)


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def _find_last_human(messages: list[BaseMessage]) -> int:
    for i in range(len(messages) - 1, -1, -1):
        if messages[i].type == "human":
            return i
    return 0


def _derive_tool_calls(messages: list[BaseMessage]) -> list[dict[str, Any]]:
    """从消息历史还原工具调用轨迹（用于持久化历史；耗时未知记 0）。"""
    calls: list[dict[str, Any]] = []
    by_id: dict[str, dict[str, Any]] = {}
    for m in messages:
        if isinstance(m, AIMessage):
            for tc in getattr(m, "tool_calls", []) or []:
                item = {
                    "name": tc.get("name", ""),
                    "label": TOOL_LABELS.get(tc.get("name", ""), tc.get("name", "")),
                    "arguments": tc.get("args", {}),
                    "result": "",
                    "status": "success",
                    "duration_ms": 0,
                }
                calls.append(item)
                if tc.get("id"):
                    by_id[str(tc["id"])] = item
        elif isinstance(m, ToolMessage):
            item = by_id.get(str(m.tool_call_id or ""))
            if item is not None:
                item["result"] = _text(m)
                item["status"] = classify_status(item["name"], item["result"])
    return calls


def _extract_rag_sources(messages: list[BaseMessage]) -> list[dict[str, Any]]:
    """从本轮的 search_family_handbook 工具结果中取 sources。"""
    sources: list[dict[str, Any]] = []
    for m in messages:
        if isinstance(m, ToolMessage) and m.name == "search_family_handbook":
            try:
                data = json.loads(_text(m))
                if isinstance(data, dict) and data.get("sources"):
                    sources = list(data["sources"])
            except Exception:
                continue
    return sources


def _source_public(src: dict[str, Any]) -> dict[str, Any]:
    return {
        "index": src.get("index"),
        "chunk_id": src.get("chunk_id"),
        "title": src.get("title", ""),
        "section": src.get("section", ""),
        "snippet": src.get("snippet", ""),
        "rerank_score": src.get("rerank_score"),
    }


class AppState:
    """应用状态：工具、模型、RAG、记忆全部在这里装配，供 FastAPI 与测试复用。"""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.family = FamilyDirectory(settings)
        self.weather = WeatherService(settings)
        self.email = EmailService(settings)
        self.embeddings = LazyHuggingFaceEmbeddings(settings)
        self.vector_manager = RAGVectorStoreManager(settings, self.embeddings)
        self.reranker = LazyBGEReranker(settings)
        self.rag = RAGService(settings, self.embeddings, self.vector_manager, self.reranker)
        self.persistence: Persistence | None = None
        self._persistence_error: str | None = None
        self._llm = None
        self._llm_error: str | None = None
        self._agents: dict[str, Any] = {}
        self._tools_by_member: dict[str, list[Any]] = {}
        self._closed = False

    # ------------------------------------------------------------------ #
    # 生命周期
    # ------------------------------------------------------------------ #
    def initialize(self) -> None:
        """建立数据库连接（checkpointer + store）。数据库不可用时记录错误但不阻止进程启动。"""
        if self.persistence is not None:
            return
        try:
            p = Persistence(self.settings, self.embeddings)
            p.initialize()
            self.persistence = p
            self._persistence_error = None
        except Exception as exc:  # noqa: BLE001
            self._persistence_error = f"{type(exc).__name__}: {str(exc)[:200]}"
            logger.error("记忆持久化初始化失败：%s", self._persistence_error)

    def ensure_persistence(self) -> Persistence:
        if self.persistence is None:
            self.initialize()
        if self.persistence is None:
            raise ChatUnavailableError(
                "会话记忆 / 长期画像服务暂时不可用。请检查 PostgreSQL 是否启动、DATABASE_URL 是否正确，"
                "并运行 `python backend/scripts/init_database.py`。"
            )
        return self.persistence

    def close(self) -> None:
        if self.persistence is not None:
            try:
                self.persistence.close()
            except Exception:
                pass
        self.persistence = None
        self._closed = True

    # ------------------------------------------------------------------ #
    # LLM / Agent 装配
    # ------------------------------------------------------------------ #
    def _ensure_llm(self):
        if self._llm is not None:
            return self._llm
        try:
            self._llm = build_chat_model(self.settings)
            self._llm_error = None
        except LLMConfigurationError as exc:
            self._llm_error = str(exc)
            raise ChatUnavailableError(str(exc)) from exc
        except Exception as exc:  # noqa: BLE001
            self._llm_error = f"{type(exc).__name__}: {str(exc)[:200]}"
            raise ChatUnavailableError(f"大模型初始化失败：{self._llm_error}") from exc
        return self._llm

    def get_agent(self, member_id: str):
        if member_id in self._agents:
            return self._agents[member_id]
        member = self.family.get(member_id)  # KeyError -> API 404
        persistence = self.ensure_persistence()
        llm = self._ensure_llm()
        tools = build_family_tools(self.settings, self.family, self.weather, self.email, self.rag)
        namespace = profile_namespace(member_id)
        manage_tool = create_manage_memory_tool(
            namespace=namespace,
            store=persistence.store,
            instructions=MANAGE_MEMORY_INSTRUCTIONS,
            name="manage_memory",
            actions_permitted=("create", "update", "delete"),
        )
        search_tool = create_search_memory_tool(
            namespace=namespace,
            store=persistence.store,
            instructions=SEARCH_MEMORY_INSTRUCTIONS,
            name="search_memory",
        )
        all_tools = [*tools, manage_tool, search_tool]
        system_prompt = build_agent_system_prompt(self.settings, member)
        agent = create_agent(
            model=llm,
            tools=all_tools,
            system_prompt=system_prompt,
            checkpointer=persistence.checkpointer,
            store=persistence.store,
            name="shiguang_family_assistant",
        )
        self._agents[member_id] = agent
        return agent

    # ------------------------------------------------------------------ #
    # 聊天
    # ------------------------------------------------------------------ #
    def chat(self, message: str, member_id: str, thread_id: str | None = None) -> dict[str, Any]:
        message = (message or "").strip()
        if not message:
            raise ValueError("消息不能为空")
        member = self.family.get(member_id)
        thread_id = (thread_id or member_id).strip() or member_id
        injection_suspected = detect_injection(message)
        if injection_suspected:
            logger.warning("检测到疑似提示词注入输入（已审计，不执行）：member=%s thread=%s", member_id, thread_id)

        agent = self.get_agent(member_id)
        trace = TraceRecorder()
        callbacks: list[Any] = [trace]
        if self.settings.callback_logging:
            callbacks.append(FamilyConsoleCallbackHandler())
        config: dict[str, Any] = {
            "configurable": {"thread_id": thread_id},
            "callbacks": callbacks,
            "recursion_limit": self.settings.agent_recursion_limit,
        }
        t0 = time.perf_counter()
        try:
            result = agent.invoke({"messages": [HumanMessage(content=message)]}, config=config)
        except Exception as exc:  # noqa: BLE001
            logger.exception("智能体执行失败：member=%s thread=%s", member_id, thread_id)
            raise ChatUnavailableError(f"智能体暂时无法完成回答：{type(exc).__name__}: {str(exc)[:220]}") from exc
        latency_ms = int((time.perf_counter() - t0) * 1000)
        messages: list[BaseMessage] = list(result.get("messages") or [])
        if not messages:
            raise ChatUnavailableError("智能体没有返回消息")

        last_ai: AIMessage | None = None
        for m in reversed(messages):
            if isinstance(m, AIMessage):
                last_ai = m
                break
        answer = _text(last_ai).strip() if last_ai is not None else ""
        if not answer:
            answer = "这次没有生成有效回答，请稍后再试一次。"

        last_human_idx = _find_last_human(messages)
        turn_msgs = messages[last_human_idx + 1 :] if last_human_idx >= 0 else messages
        trace_calls = trace.finalize()
        tool_calls = trace_calls if trace_calls else _derive_tool_calls(turn_msgs)
        sources = [_source_public(s) for s in _extract_rag_sources(turn_msgs)]
        logger.info(
            "chat 完成：member=%s thread=%s latency=%dms tools=%s sources=%d mode=%s",
            member_id,
            thread_id,
            latency_ms,
            [c["name"] for c in tool_calls],
            len(sources),
            self.settings.llm_mode,
        )
        return {
            "thread_id": thread_id,
            "member_id": member_id,
            "answer": answer,
            "tool_calls": tool_calls,
            "sources": sources,
            "latency_ms": latency_ms,
            "mode": self.settings.llm_mode,
            "model": self.settings.effective_model_label,
            "injection_suspected": bool(injection_suspected),
        }

    # ------------------------------------------------------------------ #
    # 会话历史（从 checkpointer 还原）
    # ------------------------------------------------------------------ #
    def _infer_member_id(self, thread_id: str) -> str:
        for m in self.family.list():
            mid = m["id"]
            if thread_id == mid or thread_id.startswith(f"{mid}-") or thread_id.startswith(f"{mid}:"):
                return mid
        return "dad"

    def history(self, thread_id: str, member_id: str | None = None) -> dict[str, Any]:
        thread_id = (thread_id or "dad").strip() or "dad"
        member_id = member_id or self._infer_member_id(thread_id)
        if not self.family.has(member_id):
            raise MemberNotFoundError(member_id)
        agent = self.get_agent(member_id)
        config = {"configurable": {"thread_id": thread_id}}
        try:
            snapshot = agent.get_state(config)
            values = getattr(snapshot, "values", None) or {}
            raw_messages: list[BaseMessage] = list(values.get("messages") or [])
        except Exception as exc:  # noqa: BLE001
            logger.warning("读取会话历史失败：%s", exc)
            raw_messages = []

        out: list[dict[str, Any]] = []
        pending: list[dict[str, Any]] = []
        pending_by_id: dict[str, dict[str, Any]] = {}
        rag_sources: list[dict[str, Any]] = []
        last_assistant: dict[str, Any] | None = None
        for i, m in enumerate(raw_messages):
            if isinstance(m, HumanMessage):
                out.append(
                    {
                        "id": str(getattr(m, "id", "") or f"u-{i}"),
                        "role": "user",
                        "content": _text(m),
                        "created_at": None,
                    }
                )
                pending = []
                pending_by_id = {}
                rag_sources = []
                last_assistant = None
            elif isinstance(m, AIMessage):
                tcs = getattr(m, "tool_calls", []) or []
                if tcs:
                    for tc in tcs:
                        item = {
                            "name": tc.get("name", ""),
                            "label": TOOL_LABELS.get(tc.get("name", ""), tc.get("name", "")),
                            "arguments": tc.get("args", {}),
                            "result": "",
                            "status": "success",
                            "duration_ms": 0,
                        }
                        pending.append(item)
                        if tc.get("id"):
                            pending_by_id[str(tc["id"])] = item
                    continue
                assistant = {
                    "id": str(getattr(m, "id", "") or f"a-{i}"),
                    "role": "assistant",
                    "content": _text(m),
                    "created_at": None,
                    "tool_calls": pending,
                    "sources": [_source_public(s) for s in rag_sources],
                    "latency_ms": None,
                    "mode": self.settings.llm_mode,
                }
                out.append(assistant)
                last_assistant = assistant
            elif isinstance(m, ToolMessage):
                item = pending_by_id.get(str(m.tool_call_id or ""))
                content = _text(m)
                if item is not None:
                    item["result"] = content
                    item["status"] = classify_status(item["name"], content)
                if m.name == "search_family_handbook":
                    try:
                        data = json.loads(content)
                        if isinstance(data, dict) and data.get("sources"):
                            rag_sources = list(data["sources"])
                    except Exception:
                        pass
        # 若工具消息在最终 AI 之后才被扫描到（异常顺序），补挂到最近 assistant
        if last_assistant is not None and rag_sources and not last_assistant.get("sources"):
            last_assistant["sources"] = [_source_public(s) for s in rag_sources]
        return {"thread_id": thread_id, "member_id": member_id, "messages": out}

    # ------------------------------------------------------------------ #
    # 长记忆 / 成员 / 首页 / 健康
    # ------------------------------------------------------------------ #
    def memory_profile(self, member_id: str) -> dict[str, Any]:
        if not self.family.has(member_id):
            raise MemberNotFoundError(member_id)
        member = self.family.get(member_id)
        persistence = self.ensure_persistence()
        profiles = persistence.list_profiles(member_id)
        items = [
            {
                "memory_id": p["memory_id"],
                "content": p["content"],
                "created_at": _iso(p.get("created_at")),
                "updated_at": _iso(p.get("updated_at")),
            }
            for p in profiles
        ]
        updated = max((x["updated_at"] or "" for x in items), default="") or None
        return {
            "member": {
                "id": member["id"],
                "role": member["role"],
                "name": member["name"],
                "avatar": member["avatar"],
                "color": member["color"],
            },
            "namespace": list(profile_namespace(member_id)),
            "profile": items,
            "count": len(items),
            "updated_at": updated,
        }

    def members_payload(self) -> dict[str, Any]:
        counts: dict[str, int] = {}
        try:
            counts = self.ensure_persistence().profile_counts()
        except Exception:
            counts = {}
        return {"family_name": self.family.family_name, "members": self.family.public_members(counts)}

    def _count_sections(self) -> int:
        try:
            data = json.loads(self.settings.handbook_json_file.read_text(encoding="utf-8"))
            return sum(len(ch.get("sections") or []) for ch in data.get("chapters") or [])
        except Exception:
            return 0

    def home(self) -> dict[str, Any]:
        now = datetime.now(ZoneInfo(self.settings.timezone))
        today = now.date()
        cfg: dict[str, Any] = {}
        try:
            cfg = json.loads(self.settings.home_config_file.read_text(encoding="utf-8"))
        except Exception:
            cfg = {}

        weekday_key = WEEKDAY_KEYS[today.weekday()]
        schedule_raw = (cfg.get("weekly_schedule") or {}).get(weekday_key) or []
        # 合并每日用药与健康监测（数据来自 home_config；去重后按时间排序）
        merged: list[dict[str, Any]] = [dict(x) for x in schedule_raw]
        seen_slots = {(str(x.get("time", "")), str(x.get("title", ""))) for x in merged}
        # 同一时间同一成员已有事项（如 07:30 爷爷服药）时，不再叠加详细版用药提醒
        seen_member_slots = {
            (str(x.get("time", "")), str(x.get("member_id", ""))) for x in merged
        }
        for extra in cfg.get("daily_medications") or []:
            slot = (str(extra.get("time", "")), str(extra.get("title", "")))
            member_slot = (str(extra.get("time", "")), str(extra.get("member_id", "")))
            if slot not in seen_slots and member_slot not in seen_member_slots:
                merged.append(dict(extra))
                seen_slots.add(slot)
                seen_member_slots.add(member_slot)
        for check in cfg.get("health_checks") or []:
            weekdays = check.get("weekdays") or []
            if weekdays and weekday_key not in weekdays:
                continue
            slot = (str(check.get("time", "")), str(check.get("title", "")))
            member_slot = (str(check.get("time", "")), str(check.get("member_id", "")))
            if slot not in seen_slots and member_slot not in seen_member_slots:
                merged.append(dict(check))
                seen_slots.add(slot)
                seen_member_slots.add(member_slot)
        merged.sort(key=lambda x: str(x.get("time", "23:59")))
        schedule: list[dict[str, Any]] = []
        now_hm = now.strftime("%H:%M")
        for item in merged:
            entry = dict(item)
            entry.pop("weekdays", None)
            entry.pop("window", None)
            entry.pop("rule", None)
            entry["status"] = "done" if str(item.get("time", "23:59")) <= now_hm else "todo"
            schedule.append(entry)

        # 今日天气（实时 Open-Meteo，失败回退 mock）
        try:
            w = self.weather.get_weather("石家庄", 0)
            today_weather = {
                "city": w["city"],
                "condition": w["condition"],
                "temp_low": round(float(w["temp_low"])),
                "temp_high": round(float(w["temp_high"])),
                "advice": w["short_advice"],
                "icon": w["icon"],
                "source": w["source"],
            }
        except Exception:
            fb = cfg.get("today_weather_fallback") or {
                "city": "石家庄",
                "condition": "晴",
                "temp_low": -3,
                "temp_high": 6,
                "advice": "早晚温差大，出门加一件外套",
                "icon": "sunny",
            }
            today_weather = dict(fb)

        try:
            upcoming = home_upcoming(self.settings, today=today, limit=6)
        except Exception:
            upcoming = []
        try:
            soon = bills_due_soon(self.settings, today=today)
        except Exception:
            soon = 0

        health = database_health(self.settings)
        memories = 0
        recent: list[dict[str, Any]] = []
        try:
            persistence = self.ensure_persistence()
            memories = persistence.total_memories()
            for r in persistence.recent_profiles(limit=4):
                member = self.family.get(r["member_id"]) if self.family.has(r["member_id"]) else {}
                recent.append(
                    {
                        "member_id": r["member_id"],
                        "role": member.get("role", "家人"),
                        "content": r["content"],
                        "updated_at": _iso(r.get("updated_at") or r.get("created_at")) or now.isoformat(),
                    }
                )
        except Exception:
            memories = health.get("memory_count", 0)
            # 数据库不可用时仍展示静态画像摘要，保证首页不空白
            recent = [
                {"member_id": "dad", "role": "爸爸", "content": "爸爸不吃辣，偏爱清淡家常菜；周末喜欢晨跑。", "updated_at": now.isoformat()},
                {"member_id": "mom", "role": "妈妈", "content": "妈妈对花粉过敏，喜欢白百合和烘焙。", "updated_at": now.isoformat()},
            ]

        hour = now.hour
        if 5 <= hour < 11:
            greet = "早上好"
        elif 11 <= hour < 13:
            greet = "中午好"
        elif 13 <= hour < 18:
            greet = "下午好"
        else:
            greet = "晚上好"

        quick = cfg.get("quick_prompts") or []
        return {
            "greeting": f"{greet}，张先生",
            "date_label": f"{today.year}年{today.month}月{today.day}日 · {WEEKDAY_CN[today.weekday()]}",
            "date_iso": today.isoformat(),
            "family_name": self.family.family_name,
            "today_weather": today_weather,
            "stats": {
                "members": len(self.family.list()),
                "chunks": int(health.get("chunk_count", 0)),
                "sections": self._count_sections(),
                "memories": int(memories or health.get("memory_count", 0)),
                "bills_due_soon": soon,
            },
            "members": [
                {k: m[k] for k in ("id", "role", "name", "avatar", "color", "tagline")}
                for m in self.family.list()
            ],
            "today_schedule": schedule,
            "upcoming": upcoming,
            "quick_prompts": quick,
            "recent_notes": recent,
        }

    def health(self) -> dict[str, Any]:
        db = database_health(self.settings)
        memory = {
            "checkpointer": self.settings.checkpointer_backend,
            "long_term": self.settings.long_term_backend,
            "short_term_ready": bool(db["connected"] or self.settings.checkpointer_backend == "memory"),
            "long_term_ready": bool(db["connected"] or self.settings.long_term_backend == "memory"),
            "short_term_impl": "PostgresSaver" if self.settings.checkpointer_backend == "postgres" else "InMemorySaver",
            "long_term_impl": "PostgresStore + langmem" if self.settings.long_term_backend == "postgres" else "InMemoryStore + langmem",
            "profile_namespace": "family_profiles",
        }
        status = "ok"
        if not db["connected"]:
            status = "degraded"
        if not self.settings.llm_ready:
            status = "degraded"
        return {
            "status": status,
            "app_name": self.settings.app_name,
            "version": self.settings.app_version,
            "mode": self.settings.llm_mode,
            "model": self.settings.effective_model_label,
            "llm_ready": self.settings.llm_ready,
            "database": {
                "connected": bool(db["connected"]),
                "kind": "postgresql",
                "vector_extension": db.get("vector_extension"),
                "chunk_count": db.get("chunk_count", 0),
                "memory_count": db.get("memory_count", 0),
                "checkpoint_threads": db.get("checkpoint_threads", 0),
                "metadata_type": db.get("metadata_type"),
            },
            "memory": memory,
            "rag": {
                "embedding_model": self.settings.embedding_model,
                "reranker_model": self.settings.reranker_model,
                "coarse_k": self.settings.rag_coarse_k,
                "top_n": self.settings.rag_top_n,
                "embedding_loaded": self.embeddings.loaded,
                "reranker_loaded": self.reranker.loaded,
                "reranker_device": self.reranker.device,
            },
            "awareness": {
                "mcp_enabled": self.settings.mcp_enabled,
                "search_enabled": self.settings.enable_search,
                "callback_logging": self.settings.callback_logging,
            },
            "datetime": datetime.now(ZoneInfo(self.settings.timezone)).isoformat(),
        }

    def tools_payload(self) -> dict[str, Any]:
        return {"tools": build_tool_meta()}
