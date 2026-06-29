"""Firebase Identity Toolkit REST client (server-side only, for AUTH_CLIENT_MODE=proxy)."""

from __future__ import annotations

import logging
import os
from typing import Any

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


async def send_password_reset_email(email: str) -> None:
    payload = {
        "requestType": "PASSWORD_RESET",
        "email": email,
    }
    await _post_identity("accounts:sendOobCode", payload)


async def _post_identity(path: str, payload: dict[str, Any]) -> dict[str, Any]:
    key = _web_api_key()
    url = f"{_IDENTITY_BASE}/{path}"
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(url, params={"key": key}, json=payload)
    body = response.json()
    if response.status_code >= 400:
        logger.debug("Firebase REST %s failed: %s", path, body)
        raise _parse_error_response(body)
    return body
