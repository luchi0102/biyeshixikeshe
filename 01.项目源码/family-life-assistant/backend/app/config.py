"""集中配置：所有可变参数与密钥统一从环境变量 / .env 读取。

安全约定：
1. 代码中不出现任何真实 API Key、SMTP 授权码；
2. BASE_URL / API_KEY / MODEL_NAME 等由 python-dotenv 载入；
3. 日志与健康检查只暴露“是否已配置”，不返回密钥本身。
"""

from __future__ import annotations

import asyncio
import sys
from functools import lru_cache
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Windows 下 psycopg3 异步连接不支持默认的 ProactorEventLoop；
# 必须在创建 PGEngine / 异步数据库连接前切换为 SelectorEventLoop。
# 这是课程设计中“异步 await 报错”的典型踩坑点，详见设计文档。
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

# 项目根目录：.../family-life-assistant
PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = PROJECT_ROOT / "backend"

# 要求：使用 python-dotenv 的 load_dotenv() 加载 .env；
# override=False 表示已显式传入的环境变量优先于 .env（便于 CI / 测试覆盖）。
load_dotenv(PROJECT_ROOT / ".env", override=False)


class Settings(BaseSettings):
    """应用配置。默认值面向本地演示；生产通过 .env 覆盖。"""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        populate_by_name=True,
    )

    # ---------- 应用基础 ----------
    app_name: str = "拾光家"
    app_version: str = "1.0.0"
    app_env: str = Field(default="development", validation_alias="APP_ENV")
    log_level: str = Field(default="INFO", validation_alias="LOG_LEVEL")
    cors_origins: str = Field(
        default="http://localhost:3000,http://127.0.0.1:3000,http://localhost:3001,http://127.0.0.1:3001",
        validation_alias="CORS_ORIGINS",
    )
    timezone: str = "Asia/Shanghai"

    # ---------- 大模型（OpenAI 兼容三件套） ----------
    llm_mode: Literal["openai", "scripted"] = Field(
        default="openai", validation_alias="LLM_MODE"
    )
    base_url: str = Field(
        default="https://dashscope.aliyuncs.com/compatible-mode/v1",
        validation_alias=AliasChoices("BASE_URL", "LLM_BASE_URL"),
    )
    api_key: str = Field(
        default="",
        validation_alias=AliasChoices(
            "API_KEY", "DASHSCOPE_API_KEY", "DEEPSEEK_API_KEY", "OPENAI_API_KEY"
        ),
    )
    model_name: str = Field(
        default="qwen-plus", validation_alias=AliasChoices("MODEL_NAME", "LLM_MODEL")
    )
    max_completion_tokens: int = Field(
        default=1400, validation_alias="MAX_COMPLETION_TOKENS"
    )
    temperature: float = Field(default=0.3, validation_alias="TEMPERATURE")
    enable_search: bool = Field(default=True, validation_alias="ENABLE_SEARCH")
    llm_timeout: float = Field(default=90.0, validation_alias="LLM_TIMEOUT")
    llm_max_retries: int = Field(default=1, validation_alias="LLM_MAX_RETRIES")

    # ---------- PostgreSQL / pgvector ----------
    database_url: str = Field(
        default="postgresql://family:family123@127.0.0.1:5432/family_assistant",
        validation_alias="DATABASE_URL",
    )
    rag_table_name: str = Field(
        default="family_handbook_chunks", validation_alias="RAG_TABLE_NAME"
    )
    checkpointer_backend: Literal["postgres", "memory"] = Field(
        default="postgres", validation_alias="CHECKPOINTER_BACKEND"
    )
    long_term_backend: Literal["postgres", "memory"] = Field(
        default="postgres", validation_alias="LONG_TERM_BACKEND"
    )

    # ---------- RAG 模型与参数 ----------
    embedding_model: str = Field(
        default="BAAI/bge-base-zh-v1.5", validation_alias="EMBEDDING_MODEL"
    )
    embedding_model_path: str = Field(
        default="", validation_alias="EMBEDDING_MODEL_PATH"
    )
    embedding_device: str = Field(default="cpu", validation_alias="EMBEDDING_DEVICE")
    embedding_dimension: int = Field(default=768, validation_alias="EMBEDDING_DIMENSION")
    reranker_model: str = Field(
        default="BAAI/bge-reranker-v2-m3", validation_alias="RERANKER_MODEL"
    )
    reranker_model_path: str = Field(default="", validation_alias="RERANKER_MODEL_PATH")
    reranker_device: str = Field(default="auto", validation_alias="RERANKER_DEVICE")
    reranker_score_threshold: float = Field(
        default=0.51, validation_alias="RERANKER_SCORE_THRESHOLD"
    )
    rag_chunk_size: int = Field(default=300, validation_alias="RAG_CHUNK_SIZE")
    rag_chunk_overlap: int = Field(default=100, validation_alias="RAG_CHUNK_OVERLAP")
    rag_coarse_k: int = Field(default=20, validation_alias="RAG_COARSE_K")
    rag_top_n: int = Field(default=5, validation_alias="RAG_TOP_N")
    rag_gate_enabled: bool = Field(default=True, validation_alias="RAG_GATE_ENABLED")

    # ---------- 数据文件 ----------
    handbook_path: str = Field(
        default="data/family_handbook.md", validation_alias="HANDBOOK_PATH"
    )
    handbook_json_path: str = Field(
        default="data/family_handbook.json", validation_alias="HANDBOOK_JSON_PATH"
    )
    members_path: str = Field(
        default="data/family_members.json", validation_alias="MEMBERS_PATH"
    )
    home_config_path: str = Field(
        default="data/home_config.json", validation_alias="HOME_CONFIG_PATH"
    )

    # ---------- 邮件提醒 ----------
    email_mode: Literal["dry_run", "smtp"] = Field(
        default="dry_run", validation_alias="EMAIL_MODE"
    )
    smtp_host: str = Field(default="smtp.qq.com", validation_alias="SMTP_HOST")
    smtp_port: int = Field(default=465, validation_alias="SMTP_PORT")
    smtp_username: str = Field(default="", validation_alias="SMTP_USERNAME")
    smtp_auth_code: str = Field(default="", validation_alias="SMTP_AUTH_CODE")
    smtp_from: str = Field(default="", validation_alias="SMTP_FROM")
    smtp_recipient_override: str = Field(
        default="", validation_alias="SMTP_RECIPIENT_OVERRIDE"
    )
    smtp_timeout: float = Field(default=15.0, validation_alias="SMTP_TIMEOUT")
    email_dry_run_log_path: str = Field(
        default="docs/evidence/email_outbox.jsonl",
        validation_alias="EMAIL_DRY_RUN_LOG_PATH",
    )

    # ---------- 天气 / MCP / 日志 ----------
    weather_mode: Literal["auto", "mock"] = Field(
        default="auto", validation_alias="WEATHER_MODE"
    )
    weather_timeout: float = Field(default=8.0, validation_alias="WEATHER_TIMEOUT")
    weather_cache_seconds: int = Field(default=600, validation_alias="WEATHER_CACHE_SECONDS")
    mcp_enabled: bool = Field(default=False, validation_alias="MCP_ENABLED")
    mcp_weather_script: str = Field(
        default="backend/mcp_weather_server.py", validation_alias="MCP_WEATHER_SCRIPT"
    )
    callback_logging: bool = Field(default=True, validation_alias="CALLBACK_LOGGING")
    agent_recursion_limit: int = Field(default=14, validation_alias="AGENT_RECURSION_LIMIT")
    seed_profile_memories: bool = Field(default=True, validation_alias="SEED_PROFILE_MEMORIES")

    # ---------- 派生属性 ----------
    @property
    def cors_origin_list(self) -> list[str]:
        return [x.strip() for x in self.cors_origins.split(",") if x.strip()]

    @property
    def effective_embedding_model(self) -> str:
        """优先使用本地模型目录，避免每次启动都访问外网。"""
        path = self.resolve(self.embedding_model_path)
        if self.embedding_model_path and path.exists():
            return str(path)
        return self.embedding_model

    @property
    def effective_reranker_model(self) -> str:
        path = self.resolve(self.reranker_model_path)
        if self.reranker_model_path and path.exists():
            return str(path)
        return self.reranker_model

    def resolve(self, value: str) -> Path:
        p = Path(value).expanduser()
        return p if p.is_absolute() else (PROJECT_ROOT / p)

    @property
    def handbook_file(self) -> Path:
        return self.resolve(self.handbook_path)

    @property
    def handbook_json_file(self) -> Path:
        return self.resolve(self.handbook_json_path)

    @property
    def members_file(self) -> Path:
        return self.resolve(self.members_path)

    @property
    def home_config_file(self) -> Path:
        return self.resolve(self.home_config_path)

    @property
    def effective_model_label(self) -> str:
        return "scripted-family-assistant" if self.llm_mode == "scripted" else self.model_name

    @property
    def llm_ready(self) -> bool:
        if self.llm_mode == "scripted":
            return True
        return bool(self.api_key.strip() and self.base_url.strip() and self.model_name.strip())

    @property
    def postgres_dsn(self) -> str:
        """PostgresSaver / PostgresStore / psycopg 使用纯 postgresql:// 连接串。"""
        return self.database_url.replace("postgresql+psycopg://", "postgresql://")

    @property
    def sqlalchemy_async_url(self) -> str:
        """langchain-postgres 的 PGEngine 需要 SQLAlchemy psycopg 方言。"""
        url = self.database_url
        if url.startswith("postgresql+psycopg://"):
            return url
        if url.startswith("postgresql://"):
            return "postgresql+psycopg://" + url[len("postgresql://") :]
        return url

    def public_summary(self) -> dict:
        """可用于健康检查 / 日志的安全配置摘要（不含任何密钥）。"""
        return {
            "mode": self.llm_mode,
            "model": self.effective_model_label,
            "llm_ready": self.llm_ready,
            "base_url_configured": bool(self.base_url),
            "api_key_configured": bool(self.api_key),
            "enable_search": self.enable_search,
            "embedding_model": self.embedding_model,
            "reranker_model": self.reranker_model,
            "coarse_k": self.rag_coarse_k,
            "top_n": self.rag_top_n,
            "email_mode": self.email_mode,
            "weather_mode": self.weather_mode,
            "checkpointer_backend": self.checkpointer_backend,
            "long_term_backend": self.long_term_backend,
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    get_settings.cache_clear()
