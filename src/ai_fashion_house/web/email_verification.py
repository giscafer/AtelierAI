"""Email verification orchestration for proxy / hybrid email-password signup."""

from __future__ import annotations

import logging
import os

from ai_fashion_house.web.auth import auth_proxy_enabled
from ai_fashion_house.web.auth_email import AuthEmailError, auth_email_configured, send_email_verification_email_zh
from ai_fashion_house.web.firebase_admin_links import EmailVerificationSkipped, create_email_verification_link
from ai_fashion_house.web.firebase_rest import rewrite_password_reset_link

logger = logging.getLogger(__name__)


def email_verification_action_url() -> str | None:
    explicit = os.getenv("FIREBASE_AUTH_VERIFY_EMAIL_URL", "").strip()
    if explicit:
        return explicit
    public = os.getenv("APP_PUBLIC_URL", "").strip().rstrip("/")
    return f"{public}/verify-email" if public else None


def _email_verification_action_url() -> str:
    url = email_verification_action_url()
    if not url:
        raise AuthEmailError(
            "请设置 FIREBASE_AUTH_VERIFY_EMAIL_URL 或 APP_PUBLIC_URL（用于邮件中的验证链接）",
        )
    return url


async def dispatch_email_verification_email(
    email: str,
    *,
    continue_url: str | None = None,
) -> None:
    """Send Chinese verification email with self-hosted action URL."""
    if not auth_proxy_enabled():
        return
    if not auth_email_configured():
        raise AuthEmailError(
            "须配置自定义发信（AUTH_EMAIL_FROM + SMTP 或 Resend）才能发送验证邮件。",
        )
    action_url = _email_verification_action_url()
    try:
        oob_link = await create_email_verification_link(
            email,
            continue_url=continue_url,
        )
    except EmailVerificationSkipped:
        return
    except Exception as exc:
        logger.exception("Firebase Admin email verification link failed")
        hint = (
            "无法生成邮箱验证链接。请为后端配置 GOOGLE_APPLICATION_CREDENTIALS，"
            "并确保服务账号具备 roles/firebaseauth.admin（Cloud Run 运行 SA 同理）。"
        )
        if "INSUFFICIENT_PERMISSION" in str(exc):
            hint = (
                "无法生成邮箱验证链接：当前凭证缺少 Firebase Authentication Admin 权限。"
                "本地请设置 GOOGLE_APPLICATION_CREDENTIALS 指向具备 roles/firebaseauth.admin 的服务账号；"
                "Cloud Run 请为 ai-fashion-house-sa 授予该角色（见 DEPLOY.md 或 scripts/grant-runtime-firestore.sh）。"
            )
        raise AuthEmailError(f"{hint}（{exc}）") from exc
    verify_url = rewrite_password_reset_link(oob_link, action_url)
    try:
        await send_email_verification_email_zh(email, verify_url)
    except AuthEmailError:
        raise
    except Exception as exc:
        logger.exception("Custom email verification email failed")
        raise AuthEmailError(f"邮件发送失败：{exc}") from exc
