"""Firebase Auth token verification and FastAPI dependencies."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from ai_fashion_house.db.models import UserProfile, utc_now
from ai_fashion_house.db.store import get_store

logger = logging.getLogger(__name__)

_bearer = HTTPBearer(auto_error=False)

_STORE_UNAVAILABLE_DETAIL = (
    "User profile store unavailable. Enable Cloud Firestore API for your Firebase "
    "project, or set AUTH_DISABLED=1 in .env for local dev without Firestore."
)

DEV_USER_ID = "dev-local-user"
DEV_USER_EMAIL = "dev@local.atelier"


def auth_disabled() -> bool:
    return os.getenv("AUTH_DISABLED", "").lower() in ("1", "true", "yes")


def auth_required() -> bool:
    if auth_disabled():
        return False
    return bool(os.getenv("FIREBASE_PROJECT_ID") or os.getenv("GOOGLE_CLOUD_PROJECT"))


@dataclass
class AuthUser:
    uid: str
    email: str
    display_name: str
    role: str
    status: str

    @property
    def is_admin(self) -> bool:
        return self.role in ("admin", "super_admin")

    @property
    def is_super_admin(self) -> bool:
        return self.role == "super_admin"

    @property
    def is_active(self) -> bool:
        return self.status != "suspended"


_firebase_app = None


def _init_firebase() -> None:
    global _firebase_app
    if _firebase_app is not None:
        return
    import firebase_admin
    from firebase_admin import credentials

    if firebase_admin._apps:
        _firebase_app = firebase_admin.get_app()
        return

    project = os.getenv("FIREBASE_PROJECT_ID") or os.getenv("GOOGLE_CLOUD_PROJECT")
    cred_path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
    if cred_path and os.path.isfile(cred_path):
        cred = credentials.Certificate(cred_path)
        _firebase_app = firebase_admin.initialize_app(cred, {"projectId": project})
    else:
        _firebase_app = firebase_admin.initialize_app(options={"projectId": project})


def verify_id_token(token: str) -> dict:
    _init_firebase()
    from firebase_admin import auth as firebase_auth

    return firebase_auth.verify_id_token(token)


def sync_user_from_token(decoded: dict) -> AuthUser:
    store = get_store()
    uid = decoded["uid"]
    email = decoded.get("email") or ""
    display_name = decoded.get("name") or email.split("@")[0] or uid[:8]
    avatar_url = decoded.get("picture")

    existing = store.get_user(uid)
    if existing:
        profile = UserProfile(
            uid=uid,
            email=email or existing.email,
            display_name=display_name or existing.display_name,
            avatar_url=avatar_url or existing.avatar_url,
            role=existing.role,
            status=existing.status,
            created_at=existing.created_at,
            last_login_at=utc_now(),
        )
    else:
        profile = UserProfile(
            uid=uid,
            email=email,
            display_name=display_name,
            avatar_url=avatar_url,
            role="user",
            status="active",
            last_login_at=utc_now(),
        )
    store.upsert_user(profile)
    from ai_fashion_house.services.billing import ensure_user_billing

    ensure_user_billing(uid)
    return AuthUser(
        uid=profile.uid,
        email=profile.email,
        display_name=profile.display_name,
        role=profile.role,
        status=profile.status,
    )


def _dev_user() -> AuthUser:
    store = get_store()
    existing = store.get_user(DEV_USER_ID)
    if not existing:
        store.upsert_user(
            UserProfile(
                uid=DEV_USER_ID,
                email=DEV_USER_EMAIL,
                display_name="Dev User",
                role=os.getenv("DEV_USER_ROLE", "admin"),
            )
        )
        existing = store.get_user(DEV_USER_ID)
    assert existing is not None
    return AuthUser(
        uid=existing.uid,
        email=existing.email,
        display_name=existing.display_name,
        role=existing.role,
        status=existing.status,
    )


def _is_invalid_id_token_error(exc: BaseException) -> bool:
    name = type(exc).__name__
    return name in {
        "InvalidIdTokenError",
        "ExpiredIdTokenError",
        "RevokedIdTokenError",
        "CertificateFetchError",
    }


async def get_optional_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> AuthUser | None:
    if not auth_required():
        return _dev_user()

    if not credentials or credentials.scheme.lower() != "bearer":
        return None

    try:
        decoded = verify_id_token(credentials.credentials)
    except Exception as exc:
        if _is_invalid_id_token_error(exc):
            logger.debug("Firebase ID token rejected: %s", exc)
        else:
            logger.warning("Firebase ID token verification failed: %s", exc)
        return None

    try:
        return sync_user_from_token(decoded)
    except Exception as exc:
        logger.error("User profile sync failed after valid Firebase token: %s", exc)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=_STORE_UNAVAILABLE_DETAIL,
        ) from exc


async def get_current_user(
    user: Annotated[AuthUser | None, Depends(get_optional_user)],
) -> AuthUser:
    if not auth_required():
        return _dev_user()
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Account suspended")
    return user


async def require_admin(
    user: Annotated[AuthUser, Depends(get_current_user)],
) -> AuthUser:
    if not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Admin access required")
    return user


async def require_super_admin(
    user: Annotated[AuthUser, Depends(get_current_user)],
) -> AuthUser:
    if not user.is_super_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Super admin access required")
    return user
