"""User-facing billing / credits API (A4 — plans & balance, no payment yet)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends

from ai_fashion_house.services.billing import (
    billing_contact_email,
    credits_enabled,
    get_user_billing_summary,
    list_plans,
    signup_credits,
)
from ai_fashion_house.web.auth import AuthUser, get_current_user

billing_router = APIRouter(prefix="/billing", tags=["billing"])


@billing_router.get("/status")
async def billing_status() -> dict[str, Any]:
    """Public feature flag — lets the UI hide billing when disabled."""
    return {
        "enabled": credits_enabled(),
        "contact_email": billing_contact_email(),
        "signup_credits": signup_credits() if credits_enabled() else 0,
    }


@billing_router.get("/plans")
async def billing_plans(
    _user: Annotated[AuthUser, Depends(get_current_user)],
) -> dict[str, Any]:
    return {
        "enabled": credits_enabled(),
        "plans": [p.to_dict() for p in list_plans()],
    }


@billing_router.get("/me")
async def billing_me(
    user: Annotated[AuthUser, Depends(get_current_user)],
) -> dict[str, Any]:
    if not credits_enabled():
        return {"enabled": False}
    return get_user_billing_summary(user.uid)
