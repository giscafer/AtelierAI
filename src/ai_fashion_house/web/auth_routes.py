"""Auth routes: proxy mode (email/password via Firebase REST) and public config."""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from ai_fashion_house.web.auth import (
    AuthUser,
    auth_client_mode,
    auth_disabled,
    auth_proxy_enabled,
    auth_required,
    get_optional_user,
    sync_user_from_token,
    verify_id_token,
)
from ai_fashion_house.web.auth_session import clear_auth_cookies, set_auth_cookies
from ai_fashion_house.web.firebase_rest import (
    FirebaseRestError,
    refresh_id_token,
    send_password_reset_email,
    sign_in_with_password,
    sign_up_with_password,
)

logger = logging.getLogger(__name__)

auth_router = APIRouter(prefix="/auth", tags=["auth"])


class EmailPasswordBody(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=6, max_length=128)


class PasswordResetBody(BaseModel):
    email: str = Field(min_length=3, max_length=320)


def _require_proxy_mode() -> None:
    if auth_disabled():
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Auth proxy not available")
    if not auth_proxy_enabled():
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail="Auth proxy endpoints require AUTH_CLIENT_MODE=proxy",
        )


def _auth_features() -> dict[str, bool]:
    if auth_disabled():
        return {
            "google_oauth": False,
            "magic_link": False,
            "email_password": False,
        }
    if auth_client_mode() == "proxy":
        return {
            "google_oauth": False,
            "magic_link": False,
            "email_password": True,
        }
    return {
        "google_oauth": True,
        "magic_link": True,
        "email_password": False,
    }


@auth_router.get("/config")
async def auth_config() -> dict:
    return {
        "auth_disabled": auth_disabled(),
        "auth_required": auth_required(),
        "client_mode": auth_client_mode(),
        "features": _auth_features(),
    }


def _profile_dict(user: AuthUser) -> dict:
    return {
        "uid": user.uid,
        "email": user.email,
        "display_name": user.display_name,
        "role": user.role,
        "status": user.status,
    }


async def _complete_auth_response(
    response: Response,
    tokens: dict,
) -> dict:
    id_token = tokens["idToken"]
    refresh_token = tokens["refreshToken"]
    expires_in = tokens.get("expiresIn", "3600")
    decoded = verify_id_token(id_token)
    user = sync_user_from_token(decoded)
    set_auth_cookies(
        response,
        id_token=id_token,
        refresh_token=refresh_token,
        expires_in=expires_in,
    )
    return _profile_dict(user)


@auth_router.post("/register", status_code=status.HTTP_201_CREATED)
async def auth_register(body: EmailPasswordBody, response: Response) -> dict:
    _require_proxy_mode()
    try:
        tokens = await sign_up_with_password(body.email, body.password)
    except FirebaseRestError as exc:
        raise HTTPException(exc.status_code, detail=str(exc)) from exc
    return await _complete_auth_response(response, tokens)


@auth_router.post("/login")
async def auth_login(body: EmailPasswordBody, response: Response) -> dict:
    _require_proxy_mode()
    try:
        tokens = await sign_in_with_password(body.email, body.password)
    except FirebaseRestError as exc:
        raise HTTPException(exc.status_code, detail=str(exc)) from exc
    return await _complete_auth_response(response, tokens)


@auth_router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def auth_logout(response: Response) -> None:
    _require_proxy_mode()
    clear_auth_cookies(response)


@auth_router.post("/session/refresh")
async def auth_session_refresh(
    request: Request,
    response: Response,
    user: Annotated[AuthUser | None, Depends(get_optional_user)] = None,
) -> dict:
    _require_proxy_mode()
    from ai_fashion_house.web.auth_session import COOKIE_REFRESH_TOKEN

    refresh_cookie = request.cookies.get(COOKIE_REFRESH_TOKEN)
    if not refresh_cookie:
        if user is not None:
            return _profile_dict(user)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Authentication required")

    try:
        tokens = await refresh_id_token(refresh_cookie)
    except FirebaseRestError as exc:
        clear_auth_cookies(response)
        raise HTTPException(exc.status_code, detail=str(exc)) from exc

    set_auth_cookies(
        response,
        id_token=tokens["idToken"],
        refresh_token=tokens["refreshToken"],
        expires_in=tokens.get("expiresIn", "3600"),
    )
    decoded = verify_id_token(tokens["idToken"])
    auth_user = sync_user_from_token(decoded)
    return _profile_dict(auth_user)


@auth_router.post("/password-reset", status_code=status.HTTP_204_NO_CONTENT)
async def auth_password_reset(body: PasswordResetBody) -> None:
    _require_proxy_mode()
    try:
        await send_password_reset_email(body.email)
    except FirebaseRestError as exc:
        raise HTTPException(exc.status_code, detail=str(exc)) from exc
    # Always 204 — do not reveal whether email exists
