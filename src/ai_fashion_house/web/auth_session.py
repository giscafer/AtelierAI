"""HttpOnly cookie helpers for AUTH_CLIENT_MODE=proxy."""

from __future__ import annotations

import os

from fastapi import Response

COOKIE_ID_TOKEN = "atelier_id_token"
COOKIE_REFRESH_TOKEN = "atelier_refresh"

REFRESH_COOKIE_MAX_AGE = 30 * 24 * 3600


def _cookie_secure() -> bool:
    return os.getenv("AUTH_COOKIE_SECURE", "").lower() in ("1", "true", "yes")


def _cookie_samesite() -> str:
    return os.getenv("AUTH_COOKIE_SAMESITE", "lax")


def set_auth_cookies(
    response: Response,
    *,
    id_token: str,
    refresh_token: str,
    expires_in: str | int,
) -> None:
    max_age_id = int(expires_in)
    secure = _cookie_secure()
    samesite = _cookie_samesite()
    response.set_cookie(
        key=COOKIE_ID_TOKEN,
        value=id_token,
        max_age=max_age_id,
        httponly=True,
        secure=secure,
        samesite=samesite,
        path="/",
    )
    response.set_cookie(
        key=COOKIE_REFRESH_TOKEN,
        value=refresh_token,
        max_age=REFRESH_COOKIE_MAX_AGE,
        httponly=True,
        secure=secure,
        samesite=samesite,
        path="/api/auth",
    )


def clear_auth_cookies(response: Response) -> None:
    secure = _cookie_secure()
    samesite = _cookie_samesite()
    response.delete_cookie(COOKIE_ID_TOKEN, path="/", secure=secure, samesite=samesite)
    response.delete_cookie(
        COOKIE_REFRESH_TOKEN,
        path="/api/auth",
        secure=secure,
        samesite=samesite,
    )
