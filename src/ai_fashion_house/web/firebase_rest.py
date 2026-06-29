"""Firebase Identity Toolkit REST client (server-side only, for AUTH_CLIENT_MODE=proxy)."""

from __future__ import annotations

import logging
import os
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

logger = logging.getLogger(__name__)

_IDENTITY_BASE = "https://identitytoolkit.googleapis.com/v1"
_TOKEN_URL = "https://securetoken.googleapis.com/v1/token"

# Firebase REST error message → user-facing detail
_ERROR_MESSAGES: dict[str, str] = {
    "EMAIL_EXISTS": "该邮箱已注册",
    "EMAIL_NOT_FOUND": "邮箱或密码错误",
    "INVALID_PASSWORD": "邮箱或密码错误",
    "INVALID_LOGIN_CREDENTIALS": "邮箱或密码错误",
    "INVALID_EMAIL": "邮箱格式无效",
    "WEAK_PASSWORD": "密码至少 6 位",
    "MISSING_PASSWORD": "请输入密码",
    "TOO_MANY_ATTEMPTS_TRY_LATER": "尝试次数过多，请稍后再试",
    "USER_DISABLED": "账号已被禁用",
    "OPERATION_NOT_ALLOWED": "邮箱密码登录未启用，请在 Firebase Console 开启",
    "PASSWORD_LOGIN_DISABLED": "邮箱密码登录未启用",
    "EXPIRED_OOB_CODE": "重置链接已过期，请重新申请",
    "INVALID_OOB_CODE": "重置链接无效，请重新申请",
    "INSUFFICIENT_PERMISSION": (
        "Firebase Web API Key 权限不足（服务端勿用受限 Key）。"
        "proxy 模式应使用 Admin SDK 生成链接，请配置 GOOGLE_APPLICATION_CREDENTIALS。"
    ),
}


class FirebaseRestError(Exception):
    def __init__(self, message: str, *, code: str | None = None, status_code: int = 400):
        super().__init__(message)
        self.code = code
        self.status_code = status_code


def _web_api_key() -> str:
    key = os.getenv("FIREBASE_WEB_API_KEY") or os.getenv("VITE_FIREBASE_API_KEY")
    if not key:
        raise FirebaseRestError(
            "FIREBASE_WEB_API_KEY is not configured",
            status_code=503,
        )
    return key


def _parse_error_response(data: dict[str, Any]) -> FirebaseRestError:
    err = data.get("error") or {}
    raw_message = err.get("message", "")
    # Firebase sometimes returns "MESSAGE : extra detail"
    code = raw_message.split(" : ")[0].strip() if raw_message else ""
    detail = _ERROR_MESSAGES.get(code, raw_message or "Authentication failed")
    http_status = err.get("code", 400)
    if isinstance(http_status, int) and http_status >= 500:
        status = 503
    elif code in ("EMAIL_NOT_FOUND", "INVALID_PASSWORD", "INVALID_LOGIN_CREDENTIALS"):
        status = 401
    else:
        status = 400
    return FirebaseRestError(detail, code=code or None, status_code=status)


async def sign_up_with_password(email: str, password: str) -> dict[str, Any]:
    """Register; returns idToken, refreshToken, expiresIn, localId."""
    payload = {
        "email": email,
        "password": password,
        "returnSecureToken": True,
    }
    return await _post_identity("accounts:signUp", payload)


async def sign_in_with_password(email: str, password: str) -> dict[str, Any]:
    """Sign in; returns idToken, refreshToken, expiresIn, localId."""
    payload = {
        "email": email,
        "password": password,
        "returnSecureToken": True,
    }
    return await _post_identity("accounts:signInWithPassword", payload)


async def refresh_id_token(refresh_token: str) -> dict[str, Any]:
    """Exchange refresh token for new id/refresh tokens."""
    key = _web_api_key()
    data = {
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(_TOKEN_URL, params={"key": key}, data=data)
    body = response.json()
    if response.status_code >= 400:
        logger.warning("Firebase token refresh failed: %s", body)
        raise FirebaseRestError("会话已过期，请重新登录", status_code=401)
    return {
        "idToken": body["id_token"],
        "refreshToken": body.get("refresh_token", refresh_token),
        "expiresIn": body.get("expires_in", "3600"),
        "localId": body.get("user_id", ""),
    }


def normalize_firebase_locale(lang: str | None) -> str | None:
    """Map app / browser language to Firebase Auth locale (email + action pages)."""
    if not lang:
        return None
    raw = lang.strip().replace("_", "-")
    if not raw:
        return None
    lower = raw.lower()
    primary = lower.split("-", 1)[0]
    if primary == "zh":
        if lower in ("zh-tw", "zh-hk", "zh-hant"):
            return "zh-TW"
        return "zh-CN"
    if primary == "en":
        return "en"
    return raw


def locale_from_accept_language(header: str | None) -> str | None:
    if not header:
        return None
    first = header.split(",")[0].strip().split(";")[0].strip()
    return normalize_firebase_locale(first)


def proxy_auth_locale() -> str:
    """Mainland proxy mode: auth emails and copy default to Simplified Chinese."""
    return "zh-CN"


def rewrite_password_reset_link(oob_link: str, action_url: str) -> str:
    """Replace firebaseapp.com action host with our /reset-password URL, keep query params."""
    params = parse_qs(urlparse(oob_link).query)
    flat = {key: values[0] for key, values in params.items() if values}
    base = action_url.split("?")[0].rstrip("/")
    return f"{base}?{urlencode(flat)}"


async def create_password_reset_oob_link(
    email: str,
    *,
    locale: str | None = None,
    continue_url: str | None = None,
) -> str:
    """Get reset link without Firebase sending email (returnOobLink=true)."""
    payload: dict[str, Any] = {
        "requestType": "PASSWORD_RESET",
        "email": email,
        "returnOobLink": True,
    }
    if continue_url:
        payload["continueUrl"] = continue_url
    result = await _post_identity("accounts:sendOobCode", payload, locale=locale)
    oob_link = result.get("oobLink") or ""
    if not oob_link:
        raise FirebaseRestError("无法生成密码重置链接", status_code=503)
    return oob_link


async def send_password_reset_email(
    email: str,
    *,
    locale: str | None = None,
    continue_url: str | None = None,
) -> None:
    """Let Firebase send the email (sdk / fallback)."""
    payload: dict[str, Any] = {
        "requestType": "PASSWORD_RESET",
        "email": email,
    }
    if continue_url:
        payload["continueUrl"] = continue_url
    await _post_identity("accounts:sendOobCode", payload, locale=locale)


async def verify_password_reset_oob(oob_code: str) -> dict[str, Any]:
    """Validate oobCode; returns email when code is valid."""
    return await _post_identity("accounts:resetPassword", {"oobCode": oob_code})


async def complete_password_reset_oob(oob_code: str, new_password: str) -> dict[str, Any]:
    """Set new password from email reset link oobCode."""
    return await _post_identity(
        "accounts:resetPassword",
        {"oobCode": oob_code, "newPassword": new_password},
    )


async def verify_email_oob(oob_code: str) -> dict[str, Any]:
    """Confirm email verification from link oobCode."""
    return await _post_identity("accounts:update", {"oobCode": oob_code})


async def _post_identity(
    path: str,
    payload: dict[str, Any],
    *,
    locale: str | None = None,
) -> dict[str, Any]:
    key = _web_api_key()
    url = f"{_IDENTITY_BASE}/{path}"
    headers: dict[str, str] = {}
    firebase_locale = normalize_firebase_locale(locale)
    if firebase_locale:
        headers["X-Firebase-Locale"] = firebase_locale
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(url, params={"key": key}, json=payload, headers=headers)
    body = response.json()
    if response.status_code >= 400:
        logger.debug("Firebase REST %s failed: %s", path, body)
        raise _parse_error_response(body)
    return body
