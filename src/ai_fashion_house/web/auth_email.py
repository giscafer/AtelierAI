"""Transactional auth emails (proxy mode) — custom domain sender, Chinese templates."""

from __future__ import annotations

import asyncio
import logging
import os
import re
import smtplib
from email.message import EmailMessage
from email.utils import formataddr
from typing import Any

import httpx

logger = logging.getLogger(__name__)

_FROM_RE = re.compile(r"^(.+?)\s*<([^>]+)>$")


class AuthEmailError(Exception):
    def __init__(self, message: str, *, status_code: int = 503):
        super().__init__(message)
        self.status_code = status_code


def auth_email_configured() -> bool:
    provider = _email_provider()
    if provider == "resend":
        return bool(os.getenv("RESEND_API_KEY") and _email_from())
    if provider == "smtp":
        return bool(os.getenv("AUTH_EMAIL_SMTP_HOST") and _email_from())
    return False


def _email_provider() -> str:
    return os.getenv("AUTH_EMAIL_PROVIDER", "smtp").strip().lower()


def _email_from() -> str:
    return os.getenv("AUTH_EMAIL_FROM", "").strip()


def _parse_from_header(raw: str) -> tuple[str, str]:
    match = _FROM_RE.match(raw)
    if match:
        return match.group(1).strip(), match.group(2).strip()
    return "", raw


def _app_display_name() -> str:
    return os.getenv("AUTH_EMAIL_APP_NAME", "Atelier AI").strip() or "Atelier AI"


def build_password_reset_email_zh(*, reset_url: str, to_email: str) -> dict[str, str]:
    app_name = _app_display_name()
    subject = f"【{app_name}】重置您的密码"
    text = (
        f"您好，\n\n"
        f"我们收到了重置 {app_name} 账号密码的请求。请点击以下链接设置新密码：\n\n"
        f"{reset_url}\n\n"
        f"如果您没有发起此请求，可忽略本邮件，您的密码不会被更改。\n\n"
        f"此链接有效期有限，请尽快完成操作。\n\n"
        f"— {app_name}\n"
    )
    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; line-height: 1.6; color: #222;">
  <p>您好，</p>
  <p>我们收到了重置 <strong>{app_name}</strong> 账号密码的请求。请点击下方按钮设置新密码：</p>
  <p style="margin: 28px 0;">
    <a href="{reset_url}" style="background:#1a1a1a;color:#fff;padding:12px 24px;text-decoration:none;border-radius:6px;display:inline-block;">重置密码</a>
  </p>
  <p style="font-size:14px;color:#666;">若按钮无法点击，请复制以下链接到浏览器打开：<br><a href="{reset_url}">{reset_url}</a></p>
  <p style="font-size:14px;color:#666;">如果您没有发起此请求，可忽略本邮件，您的密码不会被更改。</p>
  <p style="font-size:14px;color:#999;">— {app_name}</p>
</body>
</html>"""
    return {
        "to": to_email,
        "subject": subject,
        "text": text,
        "html": html,
    }


async def send_password_reset_email_zh(to_email: str, reset_url: str) -> None:
    if not auth_email_configured():
        raise AuthEmailError(
            "未配置 AUTH_EMAIL_FROM 与 SMTP/Resend，无法发自定义域名邮件。"
            "请设置 AUTH_EMAIL_SMTP_* 或 RESEND_API_KEY。",
        )
    content = build_password_reset_email_zh(reset_url=reset_url, to_email=to_email)
    await _dispatch_auth_email(content)


def build_email_verification_email_zh(*, verify_url: str, to_email: str) -> dict[str, str]:
    app_name = _app_display_name()
    subject = f"【{app_name}】请验证您的邮箱"
    text = (
        f"您好，\n\n"
        f"感谢注册 {app_name}。请点击以下链接验证您的邮箱地址：\n\n"
        f"{verify_url}\n\n"
        f"验证完成后即可登录使用。\n\n"
        f"如果您没有注册 {app_name}，可忽略本邮件。\n\n"
        f"— {app_name}\n"
    )
    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; line-height: 1.6; color: #222;">
  <p>您好，</p>
  <p>感谢注册 <strong>{app_name}</strong>。请点击下方按钮验证您的邮箱地址：</p>
  <p style="margin: 28px 0;">
    <a href="{verify_url}" style="background:#1a1a1a;color:#fff;padding:12px 24px;text-decoration:none;border-radius:6px;display:inline-block;">验证邮箱</a>
  </p>
  <p style="font-size:14px;color:#666;">若按钮无法点击，请复制以下链接到浏览器打开：<br><a href="{verify_url}">{verify_url}</a></p>
  <p style="font-size:14px;color:#666;">验证完成后即可登录使用。如果您没有注册，可忽略本邮件。</p>
  <p style="font-size:14px;color:#999;">— {app_name}</p>
</body>
</html>"""
    return {
        "to": to_email,
        "subject": subject,
        "text": text,
        "html": html,
    }


async def send_email_verification_email_zh(to_email: str, verify_url: str) -> None:
    if not auth_email_configured():
        raise AuthEmailError(
            "未配置 AUTH_EMAIL_FROM 与 SMTP/Resend，无法发自定义域名邮件。",
        )
    content = build_email_verification_email_zh(verify_url=verify_url, to_email=to_email)
    await _dispatch_auth_email(content)


async def _dispatch_auth_email(content: dict[str, str]) -> None:
    provider = _email_provider()
    if provider == "resend":
        await _send_resend(content)
    else:
        await asyncio.to_thread(_send_smtp, content)


def _send_smtp(content: dict[str, str]) -> None:
    host = os.getenv("AUTH_EMAIL_SMTP_HOST", "").strip()
    if not host:
        raise AuthEmailError("AUTH_EMAIL_SMTP_HOST is not set")
    port = int(os.getenv("AUTH_EMAIL_SMTP_PORT", "587"))
    user = os.getenv("AUTH_EMAIL_SMTP_USER", "").strip()
    password = os.getenv("AUTH_EMAIL_SMTP_PASSWORD", "")
    use_tls = os.getenv("AUTH_EMAIL_SMTP_USE_TLS", "1").lower() in ("1", "true", "yes")

    from_raw = _email_from()
    display, addr = _parse_from_header(from_raw)
    if not addr:
        addr = from_raw
        display = _app_display_name()

    msg = EmailMessage()
    msg["Subject"] = content["subject"]
    msg["From"] = formataddr((display, addr)) if display else addr
    msg["To"] = content["to"]
    reply_to = os.getenv("AUTH_EMAIL_REPLY_TO", "").strip()
    if reply_to:
        msg["Reply-To"] = reply_to
    msg.set_content(content["text"])
    msg.add_alternative(content["html"], subtype="html")

    with smtplib.SMTP(host, port, timeout=30) as smtp:
        if use_tls:
            smtp.starttls()
        if user:
            smtp.login(user, password or None)
        smtp.send_message(msg)
    logger.info("Password reset email sent via SMTP to %s", content["to"])


async def _send_resend(content: dict[str, str]) -> None:
    api_key = os.getenv("RESEND_API_KEY", "").strip()
    if not api_key:
        raise AuthEmailError("RESEND_API_KEY is not set")

    from_raw = _email_from()
    payload: dict[str, Any] = {
        "from": from_raw,
        "to": [content["to"]],
        "subject": content["subject"],
        "html": content["html"],
        "text": content["text"],
    }
    reply_to = os.getenv("AUTH_EMAIL_REPLY_TO", "").strip()
    if reply_to:
        payload["reply_to"] = reply_to

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {api_key}"},
            json=payload,
        )
    if response.status_code >= 400:
        logger.warning("Resend API error: %s", response.text)
        detail = response.text
        try:
            body = response.json()
            if isinstance(body.get("message"), str):
                detail = body["message"]
        except Exception:
            pass
        raise AuthEmailError(f"邮件发送失败：{detail}", status_code=503)
    logger.info("Password reset email sent via Resend to %s", content["to"])
