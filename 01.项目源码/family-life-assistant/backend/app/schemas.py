"""API 请求模型（校验 + OpenAPI 文档）。"""

from __future__ import annotations

import re

from pydantic import BaseModel, Field, field_validator

_THREAD_RE = re.compile(r"^[A-Za-z0-9_.:\-]{1,64}$")


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000, description="用户消息")
    member_id: str = Field(..., description="成员 id：dad / mom / child / grandpa / grandma")
    thread_id: str | None = Field(default=None, max_length=64, description="会话 thread_id；默认等于 member_id")

    @field_validator("message")
    @classmethod
    def _strip_message(cls, v: str) -> str:
        v = (v or "").strip()
        if not v:
            raise ValueError("消息不能为空")
        return v

    @field_validator("thread_id")
    @classmethod
    def _check_thread(cls, v: str | None) -> str | None:
        if v is None or v == "":
            return None
        v = v.strip()
        if not _THREAD_RE.match(v):
            raise ValueError("thread_id 只能包含字母、数字、下划线、短横线、点或冒号，长度 1–64")
        return v


class RagAskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=1000, description="向家庭资料库提出的问题")
    top_n: int | None = Field(default=None, ge=1, le=10, description="精排返回条数，默认读取 RAG_TOP_N=5")

    @field_validator("question")
    @classmethod
    def _strip_question(cls, v: str) -> str:
        v = (v or "").strip()
        if not v:
            raise ValueError("问题不能为空")
        return v
