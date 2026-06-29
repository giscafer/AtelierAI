"""Admin API routes (A2)."""

from __future__ import annotations

import math
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from ai_fashion_house.db.models import AuditEvent, UserProfile
from ai_fashion_house.db.store import get_store, new_audit_event
from ai_fashion_house.web.auth import AuthUser, require_admin

admin_router = APIRouter(prefix="/admin", tags=["admin"])


class UserUpdateBody(BaseModel):
    role: Literal["user", "admin", "super_admin"] | None = None
    status: Literal["active", "suspended"] | None = None


class FeedbackUpdateBody(BaseModel):
    status: str | None = None
    admin_note: str | None = Field(default=None, max_length=2000)


class BillingAdjustBody(BaseModel):
    delta: int = Field(..., ge=-1_000_000, le=1_000_000)
    note: str | None = Field(default=None, max_length=500)


class BillingPlanBody(BaseModel):
    plan_id: str = Field(..., min_length=1, max_length=32)


def _audit_event_dict(event: AuditEvent, store: Any) -> dict[str, Any]:
    data = event.to_dict()
    if event.user_id:
        user = store.get_user(event.user_id)
        data["user_email"] = user.email if user else None
    else:
        data["user_email"] = None
    return data


def _record_user_admin_action(admin: AuthUser, target_uid: str, *, changes: dict[str, Any]) -> None:
    get_store().record_audit(
        new_audit_event(
            user_id=admin.uid,
            event_type="admin.user_update",
            metadata={"target_uid": target_uid, **changes},
        )
    )


@admin_router.get("/dashboard")
async def admin_dashboard(_admin: Annotated[AuthUser, Depends(require_admin)]) -> dict[str, Any]:
    return get_store().dashboard_stats()


@admin_router.get("/users")
async def admin_list_users(
    _admin: Annotated[AuthUser, Depends(require_admin)],
    email: str | None = None,
    status: Literal["active", "suspended"] | None = None,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=10, ge=1, le=100),
) -> dict[str, Any]:
    offset = (page - 1) * limit
    users, total = get_store().list_users(
        email=email.strip() if email else None,
        status=status,
        offset=offset,
        limit=limit,
    )
    pages = math.ceil(total / limit) if total else 0
    from ai_fashion_house.services.billing import credits_enabled, get_user_billing_brief

    user_items = []
    for user in users:
        item = user.to_dict()
        if credits_enabled():
            item["billing"] = get_user_billing_brief(user.uid)
        user_items.append(item)

    return {
        "users": user_items,
        "total": total,
        "page": page,
        "limit": limit,
        "pages": pages,
    }


@admin_router.get("/users/{uid}")
async def admin_user_detail(
    uid: str,
    _admin: Annotated[AuthUser, Depends(require_admin)],
) -> dict[str, Any]:
    store = get_store()
    user = store.get_user(uid)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    audit, _ = store.list_audit_events(user_id=uid, limit=20)
    usage = store.list_usage_records(user_id=uid, limit=100)
    total_cost = sum(r.estimated_cost_usd for r in usage)

    billing_summary = None
    from ai_fashion_house.services.billing import credits_enabled, get_user_billing_summary

    if credits_enabled():
        billing_summary = get_user_billing_summary(uid)

    return {
        "user": user.to_dict(),
        "recent_audit": [_audit_event_dict(e, store) for e in audit],
        "usage_summary": {
            "total_estimated_cost_usd": round(total_cost, 4),
            "record_count": len(usage),
        },
        "usage_records": [r.to_dict() for r in usage[:50]],
        "billing": billing_summary,
    }


@admin_router.patch("/users/{uid}")
async def admin_update_user(
    uid: str,
    body: UserUpdateBody,
    admin: Annotated[AuthUser, Depends(require_admin)],
) -> dict[str, Any]:
    if body.role is None and body.status is None:
        raise HTTPException(status_code=422, detail="No fields to update")

    store = get_store()
    existing = store.get_user(uid)
    if not existing:
        raise HTTPException(status_code=404, detail="User not found")

    changes: dict[str, Any] = {}
    profile = UserProfile(
        uid=existing.uid,
        email=existing.email,
        display_name=existing.display_name,
        avatar_url=existing.avatar_url,
        role=existing.role,
        status=existing.status,
        created_at=existing.created_at,
        last_login_at=existing.last_login_at,
    )

    if body.status is not None:
        if uid == admin.uid and body.status == "suspended":
            raise HTTPException(status_code=403, detail="Cannot suspend your own account")
        if profile.status != body.status:
            profile.status = body.status
            changes["status"] = body.status

    if body.role is not None:
        if not admin.is_super_admin:
            raise HTTPException(status_code=403, detail="Super admin access required for role changes")
        if uid == admin.uid and body.role != admin.role:
            raise HTTPException(status_code=403, detail="Cannot change your own role")
        if profile.role != body.role:
            profile.role = body.role
            changes["role"] = body.role

    if not changes:
        return profile.to_dict()

    store.upsert_user(profile)
    _record_user_admin_action(admin, uid, changes=changes)
    return profile.to_dict()


@admin_router.get("/audit-events")
async def admin_audit_events(
    _admin: Annotated[AuthUser, Depends(require_admin)],
    user_id: str | None = None,
    email: str | None = None,
    event_type: str | None = None,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=10, ge=1, le=100),
) -> dict[str, Any]:
    store = get_store()
    offset = (page - 1) * limit
    events, total = store.list_audit_events(
        user_id=user_id,
        email=email.strip() if email else None,
        event_type=event_type,
        offset=offset,
        limit=limit,
    )
    pages = math.ceil(total / limit) if total else 0
    return {
        "events": [_audit_event_dict(e, store) for e in events],
        "total": total,
        "page": page,
        "limit": limit,
        "pages": pages,
    }


@admin_router.get("/usage-records")
async def admin_usage_records(
    _admin: Annotated[AuthUser, Depends(require_admin)],
    user_id: str | None = None,
    workflow: str | None = None,
    limit: int = Query(default=200, ge=1, le=500),
) -> dict[str, Any]:
    records = get_store().list_usage_records(user_id=user_id, workflow=workflow, limit=limit)
    return {"records": [r.to_dict() for r in records]}


@admin_router.get("/feedback")
async def admin_list_feedback(
    _admin: Annotated[AuthUser, Depends(require_admin)],
    status: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    items = get_store().list_feedback(status=status, limit=limit)
    return {"feedback": [f.to_dict() for f in items]}


@admin_router.patch("/feedback/{feedback_id}")
async def admin_update_feedback(
    feedback_id: str,
    body: FeedbackUpdateBody,
    _admin: Annotated[AuthUser, Depends(require_admin)],
) -> dict[str, Any]:
    updated = get_store().update_feedback(
        feedback_id,
        status=body.status,
        admin_note=body.admin_note,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Feedback not found")
    return updated.to_dict()


@admin_router.patch("/users/{uid}/billing/credits")
async def admin_adjust_user_credits(
    uid: str,
    body: BillingAdjustBody,
    admin: Annotated[AuthUser, Depends(require_admin)],
) -> dict[str, Any]:
    from ai_fashion_house.services.billing import admin_adjust_credits, credits_enabled

    if not credits_enabled():
        raise HTTPException(status_code=404, detail="Credits system disabled")
    if body.delta == 0:
        raise HTTPException(status_code=422, detail="delta must be non-zero")

    store = get_store()
    if not store.get_user(uid):
        raise HTTPException(status_code=404, detail="User not found")

    try:
        result = admin_adjust_credits(uid, delta=body.delta, note=body.note, admin_uid=admin.uid)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    _record_user_admin_action(
        admin,
        uid,
        changes={"billing_credit_delta": body.delta, "note": body.note},
    )
    return result


@admin_router.patch("/users/{uid}/billing/plan")
async def admin_change_user_plan(
    uid: str,
    body: BillingPlanBody,
    admin: Annotated[AuthUser, Depends(require_admin)],
) -> dict[str, Any]:
    from ai_fashion_house.services.billing import admin_change_plan, credits_enabled

    if not credits_enabled():
        raise HTTPException(status_code=404, detail="Credits system disabled")

    store = get_store()
    if not store.get_user(uid):
        raise HTTPException(status_code=404, detail="User not found")

    if not admin.is_super_admin:
        raise HTTPException(status_code=403, detail="Super admin access required for plan changes")

    try:
        result = admin_change_plan(uid, plan_id=body.plan_id, admin_uid=admin.uid)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    _record_user_admin_action(admin, uid, changes={"plan_id": body.plan_id})
    return result
