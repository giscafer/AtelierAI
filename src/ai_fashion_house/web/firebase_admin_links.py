"""Password reset link via Firebase Admin SDK (server credentials, not Web API Key)."""

from __future__ import annotations

import asyncio
import logging

logger = logging.getLogger(__name__)


class PasswordResetSkipped(Exception):
    """Requested email is not registered — respond 204 without sending mail."""


class EmailVerificationSkipped(Exception):
    """User not found or already verified — respond 204 without sending mail."""


def _generate_reset_link_admin(email: str, *, continue_url: str | None) -> str:
    from ai_fashion_house.web.auth import _init_firebase
    from firebase_admin import auth as firebase_auth

    _init_firebase()
    action_code_settings = None
    if continue_url:
        action_code_settings = firebase_auth.ActionCodeSettings(
            url=continue_url,
            handle_code_in_app=False,
        )
    try:
        return firebase_auth.generate_password_reset_link(
            email,
            action_code_settings=action_code_settings,
        )
    except firebase_auth.UserNotFoundError as exc:
        raise PasswordResetSkipped() from exc


async def create_password_reset_link(email: str, *, continue_url: str | None = None) -> str:
    """Generate oob reset link using service account / ADC (avoids Web API Key INSUFFICIENT_PERMISSION)."""
    return await asyncio.to_thread(_generate_reset_link_admin, email, continue_url=continue_url)


def _generate_email_verification_link_admin(email: str, *, continue_url: str | None) -> str:
    from ai_fashion_house.web.auth import _init_firebase
    from firebase_admin import auth as firebase_auth

    _init_firebase()
    action_code_settings = None
    if continue_url:
        action_code_settings = firebase_auth.ActionCodeSettings(
            url=continue_url,
            handle_code_in_app=False,
        )
    try:
        user = firebase_auth.get_user_by_email(email)
    except firebase_auth.UserNotFoundError as exc:
        raise EmailVerificationSkipped() from exc
    if user.email_verified:
        raise EmailVerificationSkipped()
    return firebase_auth.generate_email_verification_link(
        email,
        action_code_settings=action_code_settings,
    )


async def create_email_verification_link(email: str, *, continue_url: str | None = None) -> str:
    return await asyncio.to_thread(
        _generate_email_verification_link_admin,
        email,
        continue_url=continue_url,
    )
