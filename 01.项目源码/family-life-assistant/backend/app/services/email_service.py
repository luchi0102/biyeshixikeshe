"""家庭提醒邮件：QQ 邮箱 SMTP_SSL 真实发送 + 可审计的 dry-run 演练。

安全：
- 授权码只从环境变量 SMTP_AUTH_CODE 读取，日志/返回值绝不回显；
- 主题和收件地址做换行清洗，防止邮件头注入；
- 默认 EMAIL_MODE=dry_run，不向任何真实地址发信；配置 QQ 邮箱后改 smtp 才真正投递。
"""

from __future__ import annotations

import json
import re
import smtplib
import ssl
from dataclasses import asdict, dataclass
from datetime import datetime
from email.message import EmailMessage
from email.utils import formataddr
from pathlib import Path
from zoneinfo import ZoneInfo

from app.config import Settings

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
_HEADER_UNSAFE = re.compile(r"[\r\n]+")


@dataclass
class EmailResult:
    success: bool
    message: str
    to: str
    subject: str
    mode: str
    detail: str = ""


class EmailService:
    def __init__(self, settings: Settings):
        self.settings = settings

    def _clean_header(self, value: str) -> str:
        return _HEADER_UNSAFE.sub(" ", value or "").strip()

    def _log_dry_run(self, result: EmailResult, body: str) -> None:
        path: Path = self.settings.resolve(self.settings.email_dry_run_log_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        record = asdict(result)
        record.update(
            {
                "body": body,
                "created_at": datetime.now(ZoneInfo(self.settings.timezone)).isoformat(),
            }
        )
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    def send_reminder_email(self, to: str, subject: str, body: str) -> EmailResult:
        to = self._clean_header(to)
        subject = self._clean_header(subject) or "来自拾光家的家庭提醒"
        body = (body or "").strip()
        if not _EMAIL_RE.match(to):
            return EmailResult(
                False, f"提醒发送失败：收件人邮箱格式不正确（{to or '空'}）。", to, subject, self.settings.email_mode
            )
        if not body:
            return EmailResult(False, "提醒发送失败：邮件正文不能为空。", to, subject, self.settings.email_mode)
        if len(subject) > 120:
            subject = subject[:117] + "…"
        if len(body) > 4000:
            body = body[:4000] + "\n……"

        if self.settings.email_mode == "dry_run":
            result = EmailResult(
                True,
                f"提醒发送成功（演练模式，未真实投递）：收件人 {to}；主题《{subject}》。已记录到发件箱。",
                to,
                subject,
                "dry_run",
                "EMAIL_MODE=dry_run：已生成邮件并写入发件箱记录，未连接 SMTP。",
            )
            self._log_dry_run(result, body)
            return result

        # ---------- 真实 SMTP 发送（QQ 邮箱：smtp.qq.com:465 / SMTP_SSL） ----------
        username = self.settings.smtp_username.strip()
        auth_code = self.settings.smtp_auth_code.strip()
        sender = (self.settings.smtp_from or username).strip()
        if not username or not auth_code:
            return EmailResult(
                False,
                "提醒发送失败：未配置 QQ 邮箱 SMTP 用户名或授权码，请检查 .env 中 SMTP_USERNAME / SMTP_AUTH_CODE。",
                to,
                subject,
                "smtp",
            )
        if not sender or not _EMAIL_RE.match(sender):
            return EmailResult(
                False,
                "提醒发送失败：SMTP_FROM / SMTP_USERNAME 不是有效邮箱地址。",
                to,
                subject,
                "smtp",
            )

        # 演示/调试时可把所有邮件重定向到自己邮箱，避免误发给虚构地址。
        actual_to = self.settings.smtp_recipient_override.strip() or to
        if self.settings.smtp_recipient_override.strip() and not _EMAIL_RE.match(actual_to):
            return EmailResult(
                False, "提醒发送失败：SMTP_RECIPIENT_OVERRIDE 不是有效邮箱地址。", to, subject, "smtp"
            )

        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = formataddr(("拾光家 · 家庭生活小助手", sender))
        msg["To"] = formataddr(("家庭成员", actual_to))
        msg.set_content(body)

        try:
            context = ssl.create_default_context()
            with smtplib.SMTP_SSL(
                self.settings.smtp_host,
                self.settings.smtp_port,
                timeout=self.settings.smtp_timeout,
                context=context,
            ) as server:
                server.login(username, auth_code)
                server.send_message(msg)
        except smtplib.SMTPAuthenticationError:
            return EmailResult(
                False,
                "提醒发送失败：QQ 邮箱认证失败，请确认使用的是 SMTP 授权码而不是 QQ 登录密码。",
                to,
                subject,
                "smtp",
            )
        except (smtplib.SMTPException, OSError, TimeoutError) as exc:
            return EmailResult(
                False,
                f"提醒发送失败：{type(exc).__name__}: {str(exc)[:180]}",
                to,
                subject,
                "smtp",
            )

        return EmailResult(
            True,
            f"提醒发送成功：已通过 QQ 邮箱 SMTP 向 {actual_to} 发送《{subject}》。",
            to,
            subject,
            "smtp",
            "已由 smtp.qq.com:465 SMTP_SSL 受理。",
        )
