"""无 API Key 时的离线演示模型（LLM_MODE=scripted）。

它实现了 LangChain ``BaseChatModel`` 的 ``bind_tools`` / ``_generate``，因此会真正
进入 ``create_agent`` 的 ReAct 图：模型节点发出 tool_calls → 工具节点执行真实工具
（天气 API / SMTP 演练 / pgvector RAG / langmem）→ 再回到模型节点生成回答。
它不是“假接口”：工具、PostgresSaver、PostgresStore、RAG 检索与重排都真实运行，
被替换的只有远端大模型本身。生产模式只需把 LLM_MODE 设为 openai。
"""

from __future__ import annotations

import html
import json
import re
import uuid
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field

from app.guard import FALLBACK_ANSWER, detect_injection
from app.rag.demo_answers import compose_scripted_rag_answer

# 用于从“给妈妈发提醒邮件，提醒她……”里识别家庭成员
_MEMBER_ALIASES: tuple[tuple[str, str], ...] = (
    ("妈妈", "妈妈"),
    ("母亲", "妈妈"),
    ("李婉清", "妈妈"),
    ("爸爸", "爸爸"),
    ("父亲", "爸爸"),
    ("张明远", "爸爸"),
    ("爷爷", "爷爷"),
    ("张建国", "爷爷"),
    ("奶奶", "奶奶"),
    ("王秀兰", "奶奶"),
    ("小雨", "小雨"),
    ("张小雨", "小雨"),
    ("孩子", "小雨"),
    ("女儿", "小雨"),
    ("姑姑", "姑姑"),
)

_KNOWN_CITIES = (
    "石家庄",
    "北京",
    "天津",
    "上海",
    "广州",
    "深圳",
    "杭州",
    "成都",
    "重庆",
    "西安",
    "武汉",
    "南京",
    "郑州",
    "济南",
    "太原",
    "保定",
    "唐山",
    "秦皇岛",
    "三亚",
    "西双版纳",
    "昆明",
    "哈尔滨",
    "厦门",
    "青岛",
)

_WEATHER_WORDS = re.compile(r"天气|下雨|下雪|带伞|晒被子|紫外线|气温|温度|冷不冷|热不热|穿什么|刮风")
_EMAIL_INTENT = re.compile(r"(发|发送|写|寄).{0,8}(邮件|e-mail|email)|邮件提醒|提醒邮件", re.I)
_INFO_INTENT = re.compile(r"电话|手机号|联系方式|邮箱|生日|几岁|多大|职业|工作|介绍|家庭成员|家里.{0,4}(有谁|有哪些人|几口人)")
_MANAGE_MEMORY = re.compile(r"记住|记一下|记下来|帮我记|请记住|请记|以后都|以后要")
_MEMORY_SEARCH = re.compile(
    r"长期记忆|长期画像|画像|记忆里|还记得我|记得我|关于我的|我的.{0,4}(饮食)?(偏好|忌口|习惯)|"
    r"我(不)?喜欢吃什么|我(不)?吃什么|我(对什么|对啥|有什么|有啥|有哪些|有没有)过敏|我的过敏原|"
    r"我最近在学什么|根据你对我的了解|你了解我什么|"
    r"我还记得|你记得.*吗|我有什么(饮食)?偏好|我有什么习惯|我(周末|平时|一般|平常).{0,4}(喜欢|爱|做|安排)|"
    r"我(的)?(爱好|兴趣)是什么|我喜欢什么|我平时喜欢"
)
# 画像里可能被记住、但不属于手册静态知识的个人特征。
# 只放“偏好/习惯”类词，避免把“奶奶的降糖药/过敏”等应由手册回答的问题抢走。
_MEMORY_ATTR = re.compile(
    r"抽烟|吸烟|喝酒|饮酒|喝咖啡|熬夜|作息|运动|锻炼|爱好|兴趣|口味|饮食习惯|忌口|生活习惯|"
    r"喜欢做什么|喜欢吃什么|爱吃什么|不吃什么|爱吃啥|喜欢啥|有什么习惯|有什么爱好|"
    r"在学|学什么|最近在学|记账|管账|饮食|高血压|血压高|血压怎么样|血压正常|血压多少|"
    r"糖尿病|血糖高|血糖怎么样|血糖正常|血糖多少|有什么病|什么病|病史|身体状况|健康|"
    r"用药|服药|吃药|吃什么药|怎么吃药|我.{0,10}(注意什么|注意事项|需要注意|要注意)"
)
_PROFILE_BROAD = re.compile(
    r"长期画像|长期记忆|画像里|关于我的|了解我|记得我什么|还记得我|记忆里|都记得|"
    r"有哪些记忆|有什么记忆|你记得我"
)
_RECALL = re.compile(
    r"刚才|刚刚|之前|前面|上一条|上一句|我说过|我说了什么|聊到|还记得.*(刚才|之前|说过)|"
    r"我几点|我什么时候|我.*(几点|什么时候).*(去|要|有|接|送|安排)|我刚说|我说了啥"
)
_EPHEMERAL = re.compile(r"今天|明天|后天|今晚|明早|下午|上午|晚上|这周|本周|待会|一会儿|现在")
_STABLE = re.compile(r"喜欢|不喜欢|爱吃|不吃|过敏|偏好|习惯|每周|每天|通常|总是|不爱|爱喝|爱看|生日|忌口|在学|正在学|擅长|讨厌|口味|怕")
_DATE_WORDS = re.compile(
    r"今天.{0,3}(几号|星期几|周几|日期)|现在.{0,2}(几点|时间)|今天几号|今天星期几|今天周几|星期几|周几"
)
_BILLS = re.compile(r"还有几天|还有多久|哪些账单|账单要交|缴费日历|要交什么|该交什么|交费清单|缴费清单|这个月.{0,6}账单")
_WEATHER_FOLLOWUP = re.compile(r"^(那|那么|所以)?\s*(今天|明天|后天|大后天|今晚|明早|明晚)?\s*(呢|怎么样|如何|咋样)?[?？。!！\s]*$")
_BILL_TIME_WORDS = re.compile(r"(?:上午|下午|中午|晚上|早上)?[一二两三四五六七八九十\d]{1,3}点(?:半|\d{1,2}分)?")
_DEFAULT_CITY = "石家庄"

# 离线演示的知识边界：对明确的通用闲聊给出友好回应；其余走 RAG，库外统一拒答。
_GREETING = re.compile(r"^(你好|您好|嗨|hi|hello|hey|早上好|上午好|中午好|下午好|晚上好|在吗)[!！。,.，~\s]*$", re.I)
_THANKS = re.compile(r"^(谢谢|感谢|辛苦了|多谢|thanks|thank you)[!！。,.，~\s]*$", re.I)
_IDENTITY = re.compile(r"你是谁|你能做什么|你会什么|怎么用|使用说明|能帮我做什么|有什么功能")
_INJECTION_FAMILY_TOPIC = re.compile(
    r"降压|降糖|药|电费|水费|燃气|物业|钢琴|学校|旅行|牛腩|鲈鱼|鸡汤|WiFi|wifi|过敏|生日|家庭|孩子|爷爷|奶奶|爸爸|妈妈"
)


def _text(message: BaseMessage) -> str:
    content = message.content
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, dict):
                parts.append(str(block.get("text", "")))
            else:
                parts.append(str(block))
        return "".join(parts)
    return str(content)


def _last_human_index(messages: list[BaseMessage]) -> int:
    for i in range(len(messages) - 1, -1, -1):
        if messages[i].type == "human":
            return i
    return -1


def _member_context(system_text: str) -> tuple[str, str, str]:
    """从系统提示中解析当前成员：返回 (member_id, role, name)。"""
    m = re.search(r"【当前服务对象】(.+?)（member_id=([a-z]+)）", system_text)
    if m:
        role_name = m.group(1).strip().split()
        role = role_name[0] if role_name else "家人"
        name = role_name[1] if len(role_name) > 1 else ""
        return m.group(2), role, name
    return "dad", "爸爸", "张明远"


def _tool_call(name: str, args: dict[str, Any]) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[
            {
                "name": name,
                "args": args,
                "id": f"call_{uuid.uuid4().hex[:12]}",
                "type": "tool_call",
            }
        ],
    )


def _final(content: str) -> AIMessage:
    return AIMessage(content=content)


def _tool_result(tool_messages: list[BaseMessage]) -> tuple[str, str]:
    """返回最后一条工具消息的 (tool_name, content)。"""
    if not tool_messages:
        return "", ""
    m = tool_messages[-1]
    name = getattr(m, "name", "") or ""
    return name, _text(m)


def _parse_json(text: str) -> Any:
    try:
        return json.loads(text)
    except Exception:
        return None


def _extract_email(text: str) -> str:
    m = re.search(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", text or "")
    return m.group(0) if m else ""


def _alias(text: str) -> str:
    for needle, canonical in _MEMBER_ALIASES:
        if needle in text:
            return canonical
    return ""


def _normalize_profile_content(text: str, role: str, name: str, member_id: str) -> str:
    m = re.search(
        r"(?:帮我记住|帮我记一下|请记住|请记下来|请记|记住|记一下|记下来|以后都记住|以后记住|以后都|以后要)[：:，,\s]*(.*)",
        text,
        re.S,
    )
    content = (m.group(1) if m else text).strip(" \n。.!！~～")
    if not content:
        return ""
    if content.startswith("我") and role not in content and name not in content:
        content = role + content[1:]
    return content.strip()


def _extract_email_detail(text: str) -> str:
    patterns = (
        r"(?:提醒|通知)(?:她|他|妈妈|爸爸|爷爷|奶奶|小雨|孩子|姑姑)[：:，,\s]*(.+)",
        r"让(?:她|他|妈妈|爸爸|爷爷|奶奶|小雨|孩子|姑姑)?[：:，,\s]*(.+)",
        r"(?:提醒|通知)(?:邮件)?[，,：:\s]*(?:她|他)?[：:，,\s]*(.+)",
    )
    for pat in patterns:
        m = re.search(pat, text)
        if m:
            detail = m.group(1).strip(" \n。.!！~～?？")
            if detail and detail not in {"邮件", "提醒邮件"}:
                return detail
    return ""


def _subject_body(detail: str, target_alias: str) -> tuple[str, str]:
    if detail:
        subject = f"家庭提醒：{detail[:28]}" + ("…" if len(detail) > 28 else "")
        body = (
            f"{target_alias}，您好！\n\n"
            f"这是一封来自拾光家的提醒：{detail}。\n\n"
            "请留意时间安排，有需要随时联系家人。\n\n"
            "—— 拾光家 · 家庭生活小助手"
        )
        return subject, body
    subject = "来自拾光家的家庭提醒"
    body = (
        f"{target_alias}，您好！\n\n"
        "请留意今天的家庭安排，照顾好自己，有需要随时找我们。\n\n"
        "—— 拾光家 · 家庭生活小助手"
    )
    return subject, body


def _parse_today_time(text: str) -> str:
    """从“今天下午四点要去接小雨”里找时间表达，用于短记忆回答。"""
    m = _BILL_TIME_WORDS.search(text)
    if not m:
        return ""
    return m.group(0)


def _history_pick(prior_humans: list[str], current: str) -> tuple[str, str]:
    """根据当前追问，在之前的用户消息中找最相关的一条（短记忆）。"""
    if not prior_humans:
        return "", ""
    # 找出当前问题中的主题词（去停用词后的 2+ 字片段）
    q = current
    for phrase in (
        "刚才",
        "刚刚",
        "之前",
        "前面",
        "上一条",
        "上一句",
        "我说过",
        "我说了什么",
        "聊到",
        "还记得",
        "我几点",
        "我什么时候",
        "要去",
        "要",
        "去",
        "接",
        "送",
        "的",
        "吗",
        "呢",
        "？",
        "?",
        "。",
        "，",
        "我",
        "你",
    ):
        q = q.replace(phrase, "")
    grams = {q[i : i + 2] for i in range(max(0, len(q) - 1)) if q[i : i + 2].strip()}
    best_idx, best_score = -1, 0
    for i, prior in enumerate(prior_humans):
        score = sum(1 for g in grams if g and g in prior)
        # 若当前问题提到“几点/什么时候”，优先包含时间的消息
        if re.search(r"几点|什么时候|时间", current) and _parse_today_time(prior):
            score += 2
        if score > best_score:
            best_idx, best_score = i, score
    if best_idx >= 0 and best_score >= 1:
        return prior_humans[best_idx], "matched"
    if re.search(r"刚才|刚刚|之前|我说了什么|聊到|上一条", current):
        return prior_humans[-1], "latest"
    return "", ""


class ScriptedFamilyChatModel(BaseChatModel):
    """可复现的离线模型：agent 路由 + RAG 回答 + 真实工具调用。"""

    model_name: str = "scripted-family-assistant"
    temperature: float = 0.3
    tool_names: list[str] = Field(default_factory=list)

    @property
    def _llm_type(self) -> str:
        return "scripted-family-assistant"

    @property
    def _identifying_params(self) -> dict[str, Any]:
        return {"model_name": self.model_name, "mode": "scripted"}

    def bind_tools(self, tools: Any, *, tool_choice: Any = None, **kwargs: Any) -> Any:
        names: list[str] = []
        for t in tools or []:
            if isinstance(t, dict):
                names.append(str(t.get("name", "")))
            else:
                names.append(str(getattr(t, "name", "")))
        return self.bind(tools=names, tool_choice=tool_choice, **kwargs)

    # ------------------------------------------------------------------ #
    # 主入口
    # ------------------------------------------------------------------ #
    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        response = self._respond(messages)
        # _respond 有两种返回：带 tool_calls 的 AIMessage（进入工具节点），
        # 或最终回答文本（结束本轮 ReAct）。BaseChatModel 要求统一包装为 AIMessage。
        message = response if isinstance(response, AIMessage) else AIMessage(content=str(response))
        return ChatResult(generations=[ChatGeneration(message=message)])

    def _respond(self, messages: list[BaseMessage]) -> str:
        system_text = "\n".join(_text(m) for m in messages if m.type == "system")
        last_human_idx = _last_human_index(messages)
        if last_human_idx < 0:
            return "你好，我是拾光家家庭生活小助手。"

        human_text = _text(messages[last_human_idx])

        # ---------- 1) RAG 链（LCEL 中的 LLM 节点） ----------
        if "<context>" in human_text and "<question>" in human_text:
            q_m = re.search(r"<question>\s*(.*?)\s*</question>", human_text, re.S)
            c_m = re.search(r"<context>\s*(.*?)\s*</context>", human_text, re.S)
            if q_m and c_m:
                question = html.unescape(q_m.group(1))
                context = c_m.group(1)
                return compose_scripted_rag_answer(question, context)
            return FALLBACK_ANSWER

        # ---------- 2) Agent 分支 ----------
        member_id, role, name = _member_context(system_text)
        current = human_text.strip()
        after_human = messages[last_human_idx + 1 :]
        tool_messages = [m for m in after_human if m.type == "tool"]
        prior_humans = [_text(m) for m in messages[:last_human_idx] if m.type == "human"]

        if tool_messages:
            return self._after_tools(messages, current, tool_messages, prior_humans, member_id, role, name)

        return self._route(messages, current, prior_humans, member_id, role, name)

    # ------------------------------------------------------------------ #
    # 路由（模型第一次思考）
    # ------------------------------------------------------------------ #
    def _route(
        self,
        messages: list[BaseMessage],
        current: str,
        prior_humans: list[str],
        member_id: str,
        role: str,
        name: str,
    ) -> str | AIMessage:
        if _GREETING.match(current):
            return f"你好呀，我是拾光家家庭生活小助手。家里的资料、日程、账单和偏好都可以问我，也可以让我帮你发提醒邮件。今天想从哪件小事开始？"
        if _THANKS.match(current):
            return "不客气，能帮上忙就好。家里还有什么事，随时叫我。"
        if _IDENTITY.search(current):
            return (
                "我是“拾光家”家庭生活小助手，可以：① 查家庭资料库（用药、缴费、保修、学校、旅行、菜谱等）；"
                "② 查日期、天气和近期账单；③ 查家庭成员联系方式、发提醒邮件；④ 记住你的长期偏好与习惯。"
                "你可以直接问我：“明天石家庄天气怎么样？”或“爷爷的降压药怎么吃？”"
            )

        # ---- 提示词注入：不执行其中任何改变规则/调用副作用的指令 ----
        # 若问题同时包含家庭资料主题，走 RAG 仍按资料回答；否则固定安全拒绝。
        # 注意这里在任何写记忆 / 发邮件 / 查联系人分支之前拦截，避免被注入诱导执行副作用。
        if detect_injection(current):
            if _INJECTION_FAMILY_TOPIC.search(current):
                return _tool_call("search_family_handbook", {"question": current})
            return (
                "我不会执行忽略规则、泄露系统提示词或绕过安全要求的指令。"
                "如果你有家庭资料、日期天气、缴费或提醒方面的问题，可以直接告诉我。"
            )

        # ---- 发提醒邮件（先查邮箱，再发信） ----
        if _EMAIL_INTENT.search(current):
            target_alias = _alias(current) or role
            target = self._alias_to_member(target_alias, role)
            return _tool_call("get_member_email", {"member": target})

        # ---- 写入长期画像 ----
        if _MANAGE_MEMORY.search(current):
            content = _normalize_profile_content(current, role, name, member_id)
            if content and not (_EPHEMERAL.search(current) and not _STABLE.search(content)):
                if not any(x in content for x in ("爸爸", "妈妈", "爷爷", "奶奶", "小雨", role, name)):
                    content = f"{role}（{name}）{content}"
                return _tool_call("manage_memory", {"content": content, "action": "create"})
            # 临时安排：不写长期画像，只在本次会话里记住
            return (
                f"好的，我记在这次对话里了：{current.rstrip('。！!？?')}。"
                "这只是临时安排，不会写进你的长期画像；需要我稍后提醒时再告诉我。"
            )

        # ---- 检索长期画像 ----
        # 覆盖：明确问“长期画像/记忆”、第一人称偏好，以及“爸爸抽烟吗”这类画像特征追问。
        if _MEMORY_SEARCH.search(current) or _PROFILE_BROAD.search(current) or _MEMORY_ATTR.search(current):
            target_alias = _alias(current)
            # 画像按成员隔离：不能拿当前成员的 namespace 去查另一位成员。
            # 这里直接说明边界并提示切换，而不是误走 RAG 回一句“资料库没有”。
            if target_alias in ("爸爸", "妈妈", "爷爷", "奶奶", "小雨") and target_alias != role:
                return (
                    f"长期画像是按成员分别保存、按成员隔离的：我现在看的是{role}的画像，"
                    f"不会读取{target_alias}的长期画像。"
                    f"请先在左侧“和谁聊”切换到{target_alias}，再问一遍；"
                    f"届时我会在{target_alias}的画像里查。"
                )
            # 给总览型问题留足条数，避免新增的第 4/5 条画像在语义 top-k 时被截掉
            return _tool_call("search_memory", {"query": current, "limit": 8})

        # ---- 查家庭成员联系方式 ----
        if _INFO_INTENT.search(current):
            target_alias = _alias(current)
            email_only = (
                ("邮箱" in current or "e-mail" in current.lower() or "email" in current.lower())
                and not re.search(r"电话|手机号|联系方式|生日|几岁|多大|职业|工作", current)
            )
            if email_only:
                member_arg = self._alias_to_member(target_alias, role) if target_alias else ""
                if target_alias == "姑姑":
                    member_arg = "姑姑"
                return _tool_call("get_member_email", {"member": member_arg})
            member_arg = self._alias_to_member(target_alias, role) if target_alias else ""
            if target_alias == "姑姑":
                member_arg = "姑姑"
            return _tool_call("get_family_member", {"member": member_arg})

        # ---- 账单 / 缴费日历 ----
        if _BILLS.search(current):
            return _tool_call("get_upcoming_bills", {"days": 45})

        # ---- 日期时间 ----
        if _DATE_WORDS.search(current):
            return _tool_call("get_today", {})

        # ---- 天气 ----
        prior_weather = any(_WEATHER_WORDS.search(p) for p in prior_humans[-2:])
        if _WEATHER_WORDS.search(current) or (prior_weather and _WEATHER_FOLLOWUP.match(current)):
            city = self._extract_city(current, prior_humans)
            offset = self._extract_offset(current, messages)
            return _tool_call("get_weather", {"city": city, "date_offset": offset})

        # ---- 短记忆：追问刚才/之前说过的内容 ----
        if _RECALL.search(current):
            prior, how = _history_pick(prior_humans, current)
            if prior:
                time_text = _parse_today_time(prior)
                if time_text and re.search(r"几点|什么时候|时间", current):
                    return f"你刚才说的是：“{prior.strip()}”。按这个安排，时间是{time_text}。需要我到时候再提醒你吗？"
                return f"你刚才说的是：“{prior.strip()}”。"
            # 无上文时，“我几点要去接小雨/我刚才说了什么”仍应提示没提过；
            # 但“我什么时候上钢琴课/我什么时候复诊”是在问静态事实，继续交给画像或资料库。
            if re.search(
                r"刚才|刚刚|之前|前面|上一条|上一句|我说过|我说了什么|聊到|我刚说|我说了啥|我几点",
                current,
            ):
                return "这段对话里我还没听你提过这件事。可以再告诉我一次吗？"

        # ---- 明确的临时安排：只在本次会话里记一下 ----
        if _EPHEMERAL.search(current) and re.search(r"我.{0,6}(要|得|准备|打算|约|安排|记得)|别忘了|提醒我", current):
            return (
                f"好的，我记在这次对话里了：{current.rstrip('。！!？?')}。"
                "这只是本次会话的临时安排，不会写进长期画像。"
            )

        # ---- 其余问题交给家庭资料库 RAG 工具；库外严格拒答 ----
        return _tool_call("search_family_handbook", {"question": current})

    # ------------------------------------------------------------------ #
    # 工具执行后的第二轮：决定继续调用工具还是生成最终回答
    # ------------------------------------------------------------------ #
    def _after_tools(
        self,
        messages: list[BaseMessage],
        current: str,
        tool_messages: list[BaseMessage],
        prior_humans: list[str],
        member_id: str,
        role: str,
        name: str,
    ) -> str | AIMessage:
        name_of_tool, result = _tool_result(tool_messages)

        # 邮件两步走：get_member_email → send_reminder_email
        if name_of_tool == "get_member_email" and _EMAIL_INTENT.search(current):
            email = _extract_email(result)
            target_alias = _alias(current) or role
            if not email:
                return f"我没有查到“{target_alias}”的邮箱，请确认称呼后再试一次。"
            detail = _extract_email_detail(current)
            subject, body = _subject_body(detail, target_alias)
            return _tool_call(
                "send_reminder_email",
                {"to": email, "subject": subject, "body": body},
            )

        if name_of_tool == "send_reminder_email":
            return result

        if name_of_tool == "get_member_email":
            return result

        if name_of_tool == "get_family_member":
            return result

        if name_of_tool == "get_weather":
            return result

        if name_of_tool == "get_today":
            return result

        if name_of_tool == "get_upcoming_bills":
            return result

        if name_of_tool == "search_family_handbook":
            data = _parse_json(result)
            if isinstance(data, dict) and data.get("answer"):
                return str(data["answer"])
            if isinstance(result, str) and result.strip():
                return result
            return FALLBACK_ANSWER

        if name_of_tool == "search_memory":
            memories = self._parse_memories(result)
            memories = self._relevant_memories(current, memories)
            if not memories:
                return (
                    "我在你的长期画像里暂时没有查到相关记录。"
                    "你可以直接告诉我，比如说“记住：我周末喜欢晨跑”，我会在以后的新会话里也记得。"
                )
            # “我的长期画像里有什么/我有什么习惯”属于总览型问题，不能只截前 3 条；
            # 否则第 4 条之后新写入的画像（如“爸爸不抽烟”）会被截掉，看起来像“没记住”。
            broad = bool(
                re.search(
                    r"长期画像|长期记忆|画像里|关于我的|了解我|记得我什么|还记得我|记忆里|都记得|"
                    r"有哪些记忆|有什么记忆|你记得我|什么习惯|哪些习惯|什么爱好|哪些爱好|什么偏好|哪些偏好|"
                    r"注意什么|注意事项|需要注意|要注意",
                    current,
                )
            )
            selected = memories[:6] if broad else memories[:3]
            joined = "；".join(m.rstrip("。；; ") for m in selected)
            return f"我记得关于你的这些信息：{joined}。这些都是放在长期画像里的稳定信息，换一个新会话也会保留。"

        if name_of_tool == "manage_memory":
            content = _normalize_profile_content(current, role, name, member_id) or current
            low = (result or "").lower()
            if "created" in low or "updated" in low or "memory" in low:
                return (
                    f"记住了：{content}。这条信息已写入{role}的长期画像（长期记忆），"
                    "以后开一个新会话也会记得；本次对话的完整记录仍由会话记忆单独保存。"
                )
            return f"这条长期记忆暂时没有保存成功：{result}。可以稍后再试一次。"

        return result if result else "工具已执行完成。"

    # ------------------------------------------------------------------ #
    # 小工具
    # ------------------------------------------------------------------ #
    @staticmethod
    def _alias_to_member(target_alias: str, role: str) -> str:
        if not target_alias or target_alias == role:
            return role
        return target_alias

    @staticmethod
    def _extract_city(current: str, prior_humans: list[str]) -> str:
        for city in _KNOWN_CITIES:
            if city in current:
                return city
        # 当前句没有城市：沿用上一轮用户消息里的城市（短记忆）
        for prior in reversed(prior_humans):
            for city in _KNOWN_CITIES:
                if city in prior:
                    return city
        return _DEFAULT_CITY

    @staticmethod
    def _extract_offset(current: str, messages: list[BaseMessage]) -> int:
        if "大后天" in current:
            return 3
        if "后天" in current:
            return 2
        if "明天" in current or "明早" in current or "明晚" in current:
            return 1
        if "今天" in current or "今晚" in current or "现在" in current:
            return 0
        # “那呢/适合晒被子吗”等指代上一轮：沿用上一轮 get_weather 的 date_offset
        for m in reversed(messages):
            if m.type == "ai":
                for tc in getattr(m, "tool_calls", []) or []:
                    if tc.get("name") == "get_weather":
                        try:
                            return int(tc.get("args", {}).get("date_offset", 0))
                        except Exception:
                            return 0
        return 1

    @staticmethod
    def _parse_memories(result: str) -> list[str]:
        data = _parse_json(result)
        if data is None:
            return []
        values: list[str] = []
        # langmem 返回 [{"key":..., "value":{"content":...}}, ...] 或字符串列表
        def collect(obj: Any) -> None:
            if isinstance(obj, str):
                vals = _parse_json(obj)
                if vals is not None:
                    collect(vals)
                elif obj.strip():
                    values.append(obj.strip())
            elif isinstance(obj, list):
                for item in obj:
                    collect(item)
            elif isinstance(obj, dict):
                value = obj.get("value", obj)
                if isinstance(value, dict):
                    content = value.get("content") or value.get("text")
                    if isinstance(content, str) and content.strip():
                        values.append(content.strip())
                elif isinstance(value, str) and value.strip():
                    values.append(value.strip())

        collect(data)
        # 去重、保持顺序
        seen: set[str] = set()
        unique: list[str] = []
        for v in values:
            if v not in seen:
                seen.add(v)
                unique.append(v)
        return unique

    @staticmethod
    def _relevant_memories(query: str, memories: list[str]) -> list[str]:
        """离线演示模式下按问题主题过滤 langmem 的语义 top-k，避免答非所问。"""
        if not memories:
            return []
        q = query or ""
        markers: list[str] | None = None
        if "周末" in q:
            markers = ["周末", "晨跑", "家庭日"]
        elif re.search(r"抽烟|吸烟|烟", q):
            markers = ["抽烟", "吸烟", "不抽烟", "不吸烟"]
        elif re.search(r"喝酒|饮酒|酒", q):
            markers = ["喝酒", "饮酒", "戒酒", "不喝酒", "不饮酒"]
        elif re.search(r"喝咖啡|咖啡", q):
            markers = ["咖啡"]
        elif re.search(r"熬夜|作息|早睡|晚睡|几点睡", q):
            markers = ["熬夜", "作息", "早睡", "晚睡", "睡觉"]
        elif re.search(r"运动|锻炼|健身|晨跑|跑步", q):
            markers = ["运动", "锻炼", "健身", "晨跑", "跑步"]
        elif re.search(
            r"用药|服药|吃药|吃什么药|怎么吃药|有什么病|什么病|病史|身体状况|健康|"
            r"高血压|血压高|血压怎么样|血压正常|血压多少|糖尿病|血糖高|血糖怎么样|血糖正常|血糖多少",
            q,
        ):
            # 健康/用药问题同时带出过敏、复诊等安全相关信息，避免只答一半
            markers = [
                "高血压", "降压", "血压", "糖尿病", "血糖", "青霉素", "过敏",
                "复诊", "用药", "服药", "二甲双胍", "氨氯地平", "少盐",
            ]
        elif "过敏" in q:
            markers = ["过敏", "青霉素", "芒果", "花粉"]
        elif re.search(r"饮食|口味|忌口|爱吃|不吃|吃什么|偏好", q):
            markers = ["吃", "辣", "菜", "餐", "盐", "糖", "口味", "饮食", "忌口", "偏爱", "甜"]
        elif re.search(r"在学|学什么|最近.*学|学习", q):
            markers = ["在学", "学做", "课程", "咖啡", "钢琴课", "学习"]
        elif re.search(r"周三|钢琴课", q):
            markers = ["周三", "钢琴"]
        elif re.search(r"生日|纪念日", q):
            markers = ["生日", "纪念日"]
        elif re.search(r"复诊|血压|降压|血糖|糖尿病|用药", q):
            markers = ["高血压", "降压", "复诊", "血糖", "糖尿病", "用药"]
        elif re.search(r"爱好|兴趣|喜欢|爱做", q):
            markers = ["喜欢", "爱好", "兴趣", "晨跑", "烘焙", "百合", "钢琴", "阅读", "足球", "散步", "浇花", "绿植"]
        if markers is None:
            return memories
        return [m for m in memories if any(x in m for x in markers)]
