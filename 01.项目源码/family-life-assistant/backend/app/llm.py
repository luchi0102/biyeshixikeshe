"""大模型工厂：真实 ChatOpenAI 与离线演示模型共用同一接口。"""

from __future__ import annotations

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_openai import ChatOpenAI

from app.agent.scripted_llm import ScriptedFamilyChatModel
from app.config import Settings


class LLMConfigurationError(RuntimeError):
    """大模型配置缺失或不可用。"""


def build_chat_model(settings: Settings) -> BaseChatModel:
    """根据 LLM_MODE 构建 ChatOpenAI 或离线演示模型。

    ChatOpenAI 的“三件套”全部来自环境变量：
      - base_url : 千问 DashScope / DeepSeek 等 OpenAI 兼容地址
      - api_key  : 从 .env 读取，绝不硬编码
      - model    : qwen-plus / deepseek-chat 等
    可选参数：max_completion_tokens 控制成本、temperature=0.3 稳定回答、
    enable_search 通过 extra_body 下发联网搜索开关（千问支持）。
    """
    if settings.llm_mode == "scripted":
        # 离线演示：不请求外部模型；工具、RAG、记忆均真实运行。
        return ScriptedFamilyChatModel(temperature=settings.temperature)

    if not settings.llm_ready:
        raise LLMConfigurationError(
            "未配置大模型 API_KEY。请在项目根目录 .env 中填写 API_KEY、BASE_URL、MODEL_NAME；"
            "或设置 LLM_MODE=scripted 使用离线演示模式。"
        )

    kwargs: dict = {
        "model": settings.model_name,
        "api_key": settings.api_key,
        "base_url": settings.base_url,
        "temperature": settings.temperature,
        "max_completion_tokens": settings.max_completion_tokens,
        "timeout": settings.llm_timeout,
        "max_retries": settings.llm_max_retries,
    }
    # 千问 DashScope 的 OpenAI 兼容接口通过 extra_body.enable_search 开启联网搜索；
    # 若使用 DeepSeek 等不支持的供应商，请在 .env 中设置 ENABLE_SEARCH=false。
    if settings.enable_search:
        kwargs["extra_body"] = {"enable_search": True}

    return ChatOpenAI(**kwargs)
