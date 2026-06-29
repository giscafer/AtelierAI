"""Password reset orchestration for proxy (custom email) vs sdk (Firebase email)."""

from __future__ import annotations

import logging
import os

from ai_fashion_house.web.auth import auth_proxy_enabled
from ai_fashion_house.web.auth_email import AuthEmailError, auth_email_configured, send_password_reset_email_zh
from ai_fashion_house.web.firebase_admin_links import PasswordResetSkipped, create_password_reset_link
from ai_fashion_house.web.firebase_rest import (
    FirebaseRestError,
    rewrite_password_reset_link,
    send_password_reset_email,
)

logger = logging.getLogger(__name__)


def password_reset_action_url() -> str | None:
    explicit = os.getenv("FIREBASE_AUTH_ACTION_URL", "").strip()
    if explicit:
        return explicit
    public = os.getenv("APP_PUBLIC_URL", "").strip().rstrip("/")
    return f"{public}/reset-password" if public else None


def _password_reset_action_url() -> str:
    url = password_reset_action_url()
    if not url:
        raise AuthEmailError(
            "请设置 FIREBASE_AUTH_ACTION_URL 或 APP_PUBLIC_URL（用于邮件中的重置链接）",
        )
    return url


async def dispatch_password_reset_email(
    email: str,
    *,
    locale: str | None = None,
    continue_url: str | None = None,
) -> None:
    """Proxy: Chinese email from site domain via SMTP/Resend. SDK: Firebase email (English)."""
    if auth_proxy_enabled():
        if not auth_email_configured():
            raise AuthEmailError(
                "大陆 proxy 模式须配置自定义发信（AUTH_EMAIL_FROM + SMTP 或 Resend），"
                "无法使用 noreply@*.firebaseapp.com。"
            )
        action_url = _password_reset_action_url()
        try:
            oob_link = await create_password_reset_link(
                email,
                continue_url=continue_url,
            )
        except PasswordResetSkipped:
            return
        except Exception as exc:
            logger.exception("Firebase Admin password reset link failed")
            raise AuthEmailError(
                "无法生成密码重置链接。请为后端配置 GOOGLE_APPLICATION_CREDENTIALS（Firebase Admin "
                "服务账号 JSON），或本地执行 gcloud auth application-default login。"
                f"（{exc}）",
            ) from exc
        reset_url = rewrite_password_reset_link(oob_link, action_url)
        try:
            await send_password_reset_email_zh(email, reset_url)
        except AuthEmailError:
            raise
        except Exception as exc:
            logger.exception("Custom password reset email failed")
            raise AuthEmailError(f"邮件发送失败：{exc}") from exc
        return

    try:
        await send_password_reset_email(
            email,
            locale=locale or "en",
            continue_url=continue_url,
        )
    except FirebaseRestError:
        raise
