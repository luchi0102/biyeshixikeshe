"""FastAPI 入口：家庭生活小助手 REST API。

启动：uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
文档：http://127.0.0.1:8000/docs
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.agent.runtime import AppState, ChatUnavailableError
from app.config import Settings, get_settings
from app.rag.service import RAGUnavailableError
from app.schemas import ChatRequest, RagAskRequest
from app.services.family import MemberNotFoundError


def _configure_logging(settings: Settings) -> None:
    level = getattr(logging, settings.log_level.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%H:%M:%S",
    )
    # 第三方库日志略降噪；ConsoleCallbackHandler 的 agent 日志仍会输出到终端。
    for noisy in ("httpx", "httpcore", "sentence_transformers", "huggingface_hub", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    _configure_logging(settings)
    logger = logging.getLogger("app.api")
    state = AppState(settings)
    state.initialize()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        logger.info(
            "拾光家后端启动：mode=%s model=%s db=%s",
            settings.llm_mode,
            settings.effective_model_label,
            "online" if state.persistence is not None else "unavailable",
        )
        yield
        state.close()
        logger.info("拾光家后端已停止")

    app = FastAPI(
        title="拾光家 · 家庭生活小助手 API",
        description="基于 LangChain + RAG + 三层记忆的家庭智能体系统",
        version=settings.app_version,
        lifespan=lifespan,
    )
    app.state.ctx = state
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

    # -------------------------- 异常映射 --------------------------
    @app.exception_handler(MemberNotFoundError)
    async def _member_not_found(request: Request, exc: MemberNotFoundError):
        return JSONResponse(status_code=404, content={"detail": "未找到该家庭成员"})

    @app.exception_handler(ChatUnavailableError)
    async def _chat_unavailable(request: Request, exc: ChatUnavailableError):
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    @app.exception_handler(RAGUnavailableError)
    async def _rag_unavailable(request: Request, exc: RAGUnavailableError):
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    # -------------------------- 基础信息 --------------------------
    @app.get("/", tags=["meta"])
    def root() -> dict[str, Any]:
        return {
            "name": "拾光家 · 家庭生活小助手 API",
            "version": settings.app_version,
            "docs": "/docs",
            "health": "/api/health",
        }

    @app.get("/api/health", tags=["meta"])
    def health() -> dict[str, Any]:
        return state.health()

    @app.get("/api/tools", tags=["meta"])
    def tools() -> dict[str, Any]:
        return state.tools_payload()

    @app.get("/api/members", tags=["family"])
    def members() -> dict[str, Any]:
        return state.members_payload()

    @app.get("/api/home", tags=["family"])
    def home() -> dict[str, Any]:
        return state.home()

    # -------------------------- 对话与记忆 --------------------------
    @app.post("/api/chat", tags=["chat"])
    def chat(payload: ChatRequest) -> dict[str, Any]:
        try:
            return state.chat(payload.message, payload.member_id, payload.thread_id)
        except MemberNotFoundError:
            raise
        except ChatUnavailableError:
            raise
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/api/chat/history", tags=["chat"])
    def chat_history(
        thread_id: str = Query(default="dad", max_length=64),
        member_id: str | None = Query(default=None),
    ) -> dict[str, Any]:
        return state.history(thread_id, member_id)

    @app.get("/api/memory/{member_id}", tags=["memory"])
    def memory(member_id: str) -> dict[str, Any]:
        return state.memory_profile(member_id)

    # -------------------------- RAG --------------------------
    @app.post("/api/rag/ask", tags=["rag"])
    def rag_ask(payload: RagAskRequest) -> dict[str, Any]:
        try:
            return state.rag.ask(payload.question, top_n=payload.top_n)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except RAGUnavailableError:
            raise

    @app.get("/api/rag/overview", tags=["rag"])
    def rag_overview() -> dict[str, Any]:
        return state.rag.overview()

    return app


app = create_app()
