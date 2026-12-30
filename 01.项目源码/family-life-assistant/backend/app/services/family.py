"""家庭成员通讯录（虚构数据）与查询服务。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.config import Settings


class MemberNotFoundError(KeyError):
    pass


# 家庭通讯录之外的紧急联系人（同样为虚构演示数据）
EXTENDED_CONTACTS: list[dict[str, Any]] = [
    {
        "id": "aunt",
        "role": "姑姑",
        "name": "张明霞",
        "relation": "爸爸的妹妹",
        "phone": "139-0000-0301",
        "email": "zhang.mingxia@example.com",
        "note": "住石家庄市长安区，紧急情况可联系",
        "avatar": "姑",
        "color": "#8E9F8D",
    }
]


class FamilyDirectory:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.members: list[dict[str, Any]] = self._load()
        self._by_id = {m["id"]: m for m in self.members}

    def _load(self) -> list[dict[str, Any]]:
        path: Path = self.settings.members_file
        raw = json.loads(path.read_text(encoding="utf-8"))
        members = raw.get("members", raw) if isinstance(raw, dict) else raw
        normalized: list[dict[str, Any]] = []
        for m in members:
            item = dict(m)
            item.setdefault("thread_id", item.get("id"))
            item.setdefault("email", "")
            item.setdefault("phone", "")
            item.setdefault("tagline", "")
            item.setdefault("avatar", (item.get("name") or "家")[0])
            item.setdefault("color", "#D86F45")
            item.setdefault("interests", [])
            item.setdefault("allergies", [])
            normalized.append(item)
        return normalized

    @property
    def family_name(self) -> str:
        return "张先生一家"

    def list(self) -> list[dict[str, Any]]:
        return list(self.members)

    def get(self, member_id: str) -> dict[str, Any]:
        if member_id not in self._by_id:
            raise MemberNotFoundError(member_id)
        return self._by_id[member_id]

    def has(self, member_id: str) -> bool:
        return member_id in self._by_id

    @staticmethod
    def _aliases(member: dict[str, Any]) -> set[str]:
        role = member.get("role", "")
        aliases = {
            member.get("id", ""),
            member.get("name", ""),
            role,
            role.replace("孩子", "孩子"),
        }
        if role == "孩子":
            aliases.update({"女儿", "小雨", "小孩", "娃"})
        if role == "爸爸":
            aliases.update({"父亲", "老爸", "爸"})
        if role == "妈妈":
            aliases.update({"母亲", "老妈", "妈"})
        if role == "爷爷":
            aliases.update({"祖父", "老爷子"})
        if role == "奶奶":
            aliases.update({"祖母", "老太太"})
        return {a for a in aliases if a}

    def find(self, query: str) -> dict[str, Any] | None:
        """按称呼 / 姓名 / id 查找成员；支持“全家人/全部/空字符串”。"""
        q = (query or "").strip()
        if not q or q.lower() in {"all", "全部", "全家", "全家人", "家庭成员"}:
            return None
        for m in self.members:
            if q in self._aliases(m):
                return m
        # 宽松包含匹配（例如“给妈妈发”）
        for m in self.members:
            for alias in self._aliases(m):
                if len(alias) >= 2 and alias in q:
                    return m
        return None

    def find_extended(self, query: str) -> dict[str, Any] | None:
        q = (query or "").strip()
        for c in EXTENDED_CONTACTS:
            if q and (q in c["role"] or q in c["name"] or c["role"] in q):
                return c
        return None

    def public_members(self, profile_counts: dict[str, int] | None = None) -> list[dict[str, Any]]:
        """供 /api/members 与首页使用，不暴露不必要的隐私字段。"""
        counts = profile_counts or {}
        out: list[dict[str, Any]] = []
        for m in self.members:
            out.append(
                {
                    "id": m["id"],
                    "role": m["role"],
                    "name": m["name"],
                    "avatar": m["avatar"],
                    "color": m["color"],
                    "tagline": m["tagline"],
                    "thread_id": m["thread_id"],
                    "email": m["email"],
                    "profile_count": counts.get(m["id"], 0),
                }
            )
        return out

    @staticmethod
    def _describe(member: dict[str, Any]) -> str:
        lines = [
            f"{member['name']}（{member['role']}）",
            f"- 生日：{member.get('birthday', '未记录')}（{member.get('age', '?')} 岁）",
            f"- 职业/身份：{member.get('occupation', '家庭成员')}",
            f"- 电话：{member.get('phone') or '未记录'}",
            f"- 邮箱：{member.get('email') or '未记录'}",
        ]
        if member.get("tagline"):
            lines.append(f"- 家庭备注：{member['tagline']}")
        return "\n".join(lines)

    def describe_member(self, query: str = "") -> str:
        """get_family_member 工具的返回文本。"""
        q = (query or "").strip()
        if not q or q.lower() in {"all", "全部", "全家", "全家人", "家庭成员"}:
            lines = ["张先生一家共有 5 位家庭成员："]
            for i, m in enumerate(self.members, 1):
                lines.append(
                    f"{i}. {m['name']}（{m['role']}，{m.get('age', '?')} 岁，{m.get('occupation', '家庭成员')}），"
                    f"电话 {m.get('phone') or '未记录'}，邮箱 {m.get('email') or '未记录'}"
                )
            return "\n".join(lines)
        member = self.find(q)
        if member:
            return self._describe(member)
        extended = self.find_extended(q)
        if extended:
            return (
                f"{extended['name']}（{extended['role']}，{extended['relation']}）\n"
                f"- 电话：{extended['phone']}\n- 邮箱：{extended['email']}\n- 备注：{extended['note']}"
            )
        return f"未找到“{q}”的联系信息。可以试试：爸爸、妈妈、孩子、爷爷、奶奶或姑姑。"

    def email_for(self, query: str = "") -> str:
        """get_member_email 工具的返回文本。"""
        q = (query or "").strip()
        if not q or q.lower() in {"all", "全部", "全家", "全家人", "家庭成员"}:
            lines = ["家庭成员的邮箱："]
            for m in self.members:
                lines.append(f"- {m['role']} {m['name']}：{m.get('email') or '未记录'}")
            for c in EXTENDED_CONTACTS:
                lines.append(f"- {c['role']} {c['name']}：{c['email']}")
            return "\n".join(lines)
        member = self.find(q)
        if member:
            if not member.get("email"):
                return f"{member['name']}（{member['role']}）没有登记邮箱。"
            return f"{member['name']}（{member['role']}）的邮箱是 {member['email']}。"
        extended = self.find_extended(q)
        if extended:
            return f"{extended['name']}（{extended['role']}）的邮箱是 {extended['email']}。"
        return f"未找到“{q}”的邮箱，请确认称呼。"

    def all_emails(self) -> set[str]:
        return {m["email"].lower() for m in self.members if m.get("email")} | {
            c["email"].lower() for c in EXTENDED_CONTACTS
        }
