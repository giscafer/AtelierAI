"""Auth routes: proxy mode (email/password via Firebase REST) and public config."""

from __future__ import annotations

import logging
import os
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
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
from ai_fashion_house.web.auth_email import AuthEmailError, auth_email_configured
from ai_fashion_house.web.email_verification import (
    dispatch_email_verification_email,
    email_verification_action_url,
)
from ai_fashion_house.web.password_reset import dispatch_password_reset_email, password_reset_action_url
from ai_fashion_house.web.firebase_rest import (
    FirebaseRestError,
    complete_password_reset_oob,
    refresh_id_token,
    sign_in_with_password,
    sign_up_with_password,
    verify_email_oob,
    verify_password_reset_oob,
)

logger = logging.getLogger(__name__)

auth_router = APIRouter(prefix="/auth", tags=["auth"])


class EmailPasswordBody(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=6, max_length=128)


class PasswordResetBody(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    lang: str | None = Field(default=None, max_length=16)
    continue_url: str | None = Field(default=None, max_length=512)


class PasswordResetConfirmBody(BaseModel):
    oob_code: str = Field(min_length=10, max_length=2048)
    password: str = Field(min_length=6, max_length=128)


class EmailOnlyBody(BaseModel):
    email: str = Field(min_length=3, max_length=320)


class OobCodeBody(BaseModel):
    oob_code: str = Field(min_length=10, max_length=2048)


def _require_proxy_mode() -> None:
    if auth_disabled():
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Auth proxy not available")
    if not auth_proxy_enabled():
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail="Auth proxy endpoints require AUTH_CLIENT_MODE=proxy or hybrid",
        )


def _auth_features() -> dict[str, bool]:
    if auth_disabled():
        return {
            "google_oauth": False,
            "magic_link": False,
            "email_password": False,
        }
    mode = auth_client_mode()
    if mode == "proxy":
        return {
            "google_oauth": False,
            "magic_link": False,
            "email_password": True,
        }
    if mode == "hybrid":
        return {
            "google_oauth": True,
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
        "password_reset_path": "/reset-password",
        "password_reset_action_url": password_reset_action_url(),
        "email_verification_path": "/verify-email",
        "email_verification_action_url": email_verification_action_url(),
        "custom_auth_email": auth_email_configured(),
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
async def auth_register(body: EmailPasswordBody) -> dict:
    _require_proxy_mode()
    try:
        await sign_up_with_password(body.email, body.password)
    except FirebaseRestError as exc:
        raise HTTPException(exc.status_code, detail=str(exc)) from exc
    try:
        await dispatch_email_verification_email(body.email)
    except AuthEmailError as exc:
        raise HTTPException(exc.status_code, detail=str(exc)) from exc
    return {"email": body.email, "verification_sent": True}


@auth_router.post("/login")
async def auth_login(body: EmailPasswordBody, response: Response) -> dict:
    _require_proxy_mode()
    try:
        tokens = await sign_in_with_password(body.email, body.password)
    except FirebaseRestError as exc:
        raise HTTPException(exc.status_code, detail=str(exc)) from exc
    decoded = verify_id_token(tokens["idToken"])
    if not decoded.get("email_verified"):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="请先验证邮箱后再登录。如未收到邮件，可在登录页重新发送验证邮件。",
        )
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
    continue_url = body.continue_url or os.getenv("FIREBASE_AUTH_CONTINUE_URL")
    try:
        await dispatch_password_reset_email(
            body.email,
            continue_url=continue_url,
        )
    except AuthEmailError as exc:
        raise HTTPException(exc.status_code, detail=str(exc)) from exc
    except FirebaseRestError as exc:
        raise HTTPException(exc.status_code, detail=str(exc)) from exc
    # Always 204 — do not reveal whether email exists


@auth_router.get("/password-reset/verify")
async def auth_password_reset_verify(
    oob_code: Annotated[str, Query(min_length=10, max_length=2048, alias="oob_code")],
) -> dict:
    _require_proxy_mode()
    try:
        result = await verify_password_reset_oob(oob_code)
    except FirebaseRestError as exc:
        raise HTTPException(exc.status_code, detail=str(exc)) from exc
    email = result.get("email", "")
    masked = email
    if "@" in email:
        local, domain = email.split("@", 1)
        masked = f"{local[:2]}***@{domain}" if len(local) > 2 else f"*@{domain}"
    return {"email": email, "email_masked": masked}


@auth_router.post("/password-reset/confirm")
async def auth_password_reset_confirm(body: PasswordResetConfirmBody) -> dict:
    _require_proxy_mode()
    try:
        result = await complete_password_reset_oob(body.oob_code, body.password)
    except FirebaseRestError as exc:
        raise HTTPException(exc.status_code, detail=str(exc)) from exc
    return {"email": result.get("email", ""), "success": True}


@auth_router.post("/email-verification/resend", status_code=status.HTTP_204_NO_CONTENT)
async def auth_email_verification_resend(body: EmailOnlyBody) -> None:
    _require_proxy_mode()
    try:
        await dispatch_email_verification_email(body.email)
    except AuthEmailError as exc:
        raise HTTPException(exc.status_code, detail=str(exc)) from exc
    # Always 204 — do not reveal whether email exists or is already verified


@auth_router.post("/email-verification/confirm")
async def auth_email_verification_confirm(body: OobCodeBody) -> dict:
    _require_proxy_mode()
    try:
        result = await verify_email_oob(body.oob_code)
    except FirebaseRestError as exc:
        raise HTTPException(exc.status_code, detail=str(exc)) from exc
    email = result.get("email", "")
    return {"email": email, "email_verified": bool(result.get("emailVerified")), "success": True}
