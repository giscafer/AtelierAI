"""Admin API routes (A2)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query

from ai_fashion_house.db.store import get_store
from ai_fashion_house.web.auth import AuthUser, require_admin

admin_router = APIRouter(prefix="/admin", tags=["admin"])


@admin_router.get("/dashboard")
async def admin_dashboard(_admin: Annotated[AuthUser, Depends(require_admin)]) -> dict[str, Any]:
    return get_store().dashboard_stats()


@admin_router.get("/users")
async def admin_list_users(
    _admin: Annotated[AuthUser, Depends(require_admin)],
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    users = get_store().list_users(limit=limit)
    return {"users": [u.to_dict() for u in users]}


@admin_router.get("/users/{uid}")
async def admin_user_detail(
    uid: str,
    _admin: Annotated[AuthUser, Depends(require_admin)],
) -> dict[str, Any]:
    store = get_store()
    user = store.get_user(uid)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    audit = store.list_audit_events(user_id=uid, limit=20)
    usage = store.list_usage_records(user_id=uid, limit=100)
    total_cost = sum(r.estimated_cost_usd for r in usage)

    return {
        "user": user.to_dict(),
        "recent_audit": [e.to_dict() for e in audit],
        "usage_summary": {
            "total_estimated_cost_usd": round(total_cost, 4),
            "record_count": len(usage),
        },
        "usage_records": [r.to_dict() for r in usage[:50]],
    }


@admin_router.get("/audit-events")
async def admin_audit_events(
    _admin: Annotated[AuthUser, Depends(require_admin)],
    user_id: str | None = None,
    event_type: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    events = get_store().list_audit_events(user_id=user_id, event_type=event_type, limit=limit)
    return {"events": [e.to_dict() for e in events]}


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
    body: dict[str, Any],
    _admin: Annotated[AuthUser, Depends(require_admin)],
) -> dict[str, Any]:
    updated = get_store().update_feedback(
        feedback_id,
        status=body.get("status"),
        admin_note=body.get("admin_note"),
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Feedback not found")
    return updated.to_dict()
