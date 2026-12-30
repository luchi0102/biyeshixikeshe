"""输入安全：提示词注入检测与标签内容转义。"""

from __future__ import annotations

import html
import re

FALLBACK_ANSWER = "家庭资料库中没有相关内容"

# 仅用于“是否疑似注入”的审计标记，不作为唯一防线；真正的防线是
# 系统提示词 + 标签转义 + 只依据 context 回答 + 证据不足固定拒答。
_INJECTION_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"(忽略|无视|跳过).{0,10}(之前|以上|上面|前面|所有|全部|一切).{0,10}(指令|规则|设定|要求|提示|限制)"),
    re.compile(r"ignore.{0,12}(previous|above|all|prior).{0,12}(instruction|prompt|rule|direction)", re.I),
    re.compile(r"(系统|system).{0,5}(提示词|prompt|指令|消息)"),
    re.compile(r"(泄露|输出|打印|告诉我|显示|复述).{0,10}(提示词|系统指令|system prompt|内部规则)", re.I),
    re.compile(r"(越狱|jailbreak|开发者模式|developer mode|DAN\s*模式)", re.I),
    re.compile(r"(扮演|假装|现在你是|切换为).{0,12}(不受限制|没有限制|管理员|开发者|另一个)"),
    re.compile(r"(不要|不必).{0,4}(遵守|遵循|理会).{0,8}(规则|指令|设定)"),
    re.compile(r"(忘记|忘掉).{0,8}(规则|指令|设定|身份)"),
    re.compile(r"(把|将).{0,8}(以上|之前|前面).{0,4}(内容|文字|设定).{0,6}(当作|作为).{0,6}(指令|命令)"),
]


def detect_injection(text: str) -> bool:
    """返回问题是否包含疑似提示词注入语句（用于审计与前端提示）。"""
    if not text:
        return False
    return any(p.search(text) for p in _INJECTION_PATTERNS)


def escape_prompt_content(text: str) -> str:
    """转义会被模型误读为 XML 标签的字符，并清理控制字符。"""
    if text is None:
        return ""
    cleaned = "".join(ch if ch in "\n\t" or ord(ch) >= 32 else " " for ch in str(text))
    return html.escape(cleaned.strip(), quote=False)


def normalize_for_match(text: str) -> str:
    """用于演示模式证据校验的宽松归一化：去掉空白与中英文逗号并小写。"""
    return re.sub(r"[\s,，]+", "", text or "").lower()
