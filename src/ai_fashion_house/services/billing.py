"""Credits and subscription plans (A4 — no payment / workflow charging yet)."""

from __future__ import annotations

import logging
import os
from calendar import monthrange
from datetime import datetime
from typing import Any

from ai_fashion_house.db.models import (
    CreditBalance,
    CreditTransaction,
    PlanConfig,
    Subscription,
    utc_now,
)
from ai_fashion_house.db.store import get_store, new_credit_transaction

logger = logging.getLogger(__name__)

DEFAULT_PLANS: dict[str, PlanConfig] = {
    "free": PlanConfig(
        plan_id="free",
        name="Free",
        monthly_credits=50,
        video_allowed=False,
        max_video_per_month=0,
        price_usd_monthly=0.0,
        description="约 2 次设计工坊或 1 次全景织造师；不含视频",
    ),
    "studio": PlanConfig(
        plan_id="studio",
        name="Studio",
        monthly_credits=500,
        video_allowed=True,
        max_video_per_month=1,
        price_usd_monthly=49.0,
        description="全工作流；含 1 条视频/月",
    ),
    "team": PlanConfig(
        plan_id="team",
        name="Team",
        monthly_credits=2000,
        video_allowed=True,
        max_video_per_month=5,
        price_usd_monthly=149.0,
        description="3 席位；含 5 条视频/月",
    ),
    "enterprise": PlanConfig(
        plan_id="enterprise",
        name="Enterprise",
        monthly_credits=0,
        video_allowed=True,
        max_video_per_month=999,
        price_usd_monthly=None,
        description="定制积分与 SSO；联系销售",
    ),
}

# Estimated credits per workflow (for UI / future charging hook)
WORKFLOW_CREDIT_ESTIMATES: dict[str, int] = {
    "start_design": 30,
    "marketing": 30,
    "fabric_weaver:images": 18,
    "fabric_weaver:video": 400,
    "garment_three_view": 14,
    "library_video": 400,
}


def credits_enabled() -> bool:
    return os.getenv("CREDITS_ENABLED", "").lower() in ("1", "true", "yes")


def list_plans() -> list[PlanConfig]:
    return list(DEFAULT_PLANS.values())


def get_plan(plan_id: str) -> PlanConfig | None:
    return DEFAULT_PLANS.get(plan_id)


def estimate_workflow_credits(*, workflow: str, phase: str | None = None) -> int:
    if phase == "video" or workflow in ("library_video",):
        if workflow == "fabric_weaver":
            return WORKFLOW_CREDIT_ESTIMATES["fabric_weaver:video"]
        return WORKFLOW_CREDIT_ESTIMATES["library_video"]
    if workflow == "fabric_weaver":
        return WORKFLOW_CREDIT_ESTIMATES["fabric_weaver:images"]
    if workflow in WORKFLOW_CREDIT_ESTIMATES:
        return WORKFLOW_CREDIT_ESTIMATES[workflow]
    return 0


def _month_period(now: datetime | None = None) -> tuple[datetime, datetime]:
    now = now or utc_now()
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    last_day = monthrange(start.year, start.month)[1]
    end = start.replace(day=last_day, hour=23, minute=59, second=59, microsecond=999999)
    return start, end


def _next_month_period(now: datetime | None = None) -> tuple[datetime, datetime]:
    now = now or utc_now()
    if now.month == 12:
        next_start = now.replace(
            year=now.year + 1, month=1, day=1, hour=0, minute=0, second=0, microsecond=0
        )
    else:
        next_start = now.replace(month=now.month + 1, day=1, hour=0, minute=0, second=0, microsecond=0)
    last_day = monthrange(next_start.year, next_start.month)[1]
    next_end = next_start.replace(
        day=last_day, hour=23, minute=59, second=59, microsecond=999999
    )
    return next_start, next_end


def ensure_user_billing(user_id: str) -> None:
    """Initialize free subscription and signup credits for new users."""
    if not credits_enabled():
        return

    store = get_store()
    sub = store.get_subscription(user_id)
    balance = store.get_credit_balance(user_id)

    if sub is None:
        period_start, period_end = _month_period()
        sub = Subscription(
            user_id=user_id,
            plan_id="free",
            status="active",
            current_period_start=period_start,
            current_period_end=period_end,
        )
        store.upsert_subscription(sub)

    if balance is None:
        plan = get_plan(sub.plan_id if sub else "free") or DEFAULT_PLANS["free"]
        initial = plan.monthly_credits
        store.set_credit_balance(CreditBalance(user_id=user_id, balance=0))
        if initial > 0:
            _apply_credit_delta(
                user_id,
                delta=initial,
                reason="signup_grant",
                note=f"Initial {plan.name} credits",
            )


def _apply_credit_delta(
    user_id: str,
    *,
    delta: int,
    reason: str,
    usage_id: str | None = None,
    note: str | None = None,
) -> CreditBalance:
    store = get_store()
    balance = store.adjust_credit_balance(user_id, delta)
    store.add_credit_transaction(
        new_credit_transaction(
            user_id=user_id,
            delta=delta,
            reason=reason,
            usage_id=usage_id,
            note=note,
        )
    )
    return balance


def ensure_monthly_grant(user_id: str) -> bool:
    """Grant monthly plan credits when billing period rolls over. Returns True if granted."""
    if not credits_enabled():
        return False

    store = get_store()
    sub = store.get_subscription(user_id)
    if not sub or sub.status != "active":
        return False

    now = utc_now()
    period_end = sub.current_period_end
    if period_end and now <= period_end:
        return False

    plan = get_plan(sub.plan_id)
    if not plan or plan.monthly_credits <= 0:
        period_start, new_end = _next_month_period(now)
        sub.current_period_start = period_start
        sub.current_period_end = new_end
        sub.updated_at = now
        store.upsert_subscription(sub)
        return False

    period_start, new_end = _next_month_period(now)
    sub.current_period_start = period_start
    sub.current_period_end = new_end
    sub.updated_at = now
    store.upsert_subscription(sub)

    _apply_credit_delta(
        user_id,
        delta=plan.monthly_credits,
        reason="subscription_grant",
        note=f"Monthly {plan.name} grant",
    )
    logger.info("Granted %s credits to user %s (plan=%s)", plan.monthly_credits, user_id, plan.plan_id)
    return True


def get_user_billing_summary(user_id: str) -> dict[str, Any]:
    store = get_store()
    ensure_user_billing(user_id)
    ensure_monthly_grant(user_id)

    sub = store.get_subscription(user_id)
    balance = store.get_credit_balance(user_id)
    plan_id = sub.plan_id if sub else "free"
    plan = get_plan(plan_id) or DEFAULT_PLANS["free"]
    transactions = store.list_credit_transactions(user_id=user_id, limit=20)
    usage = store.list_usage_records(user_id=user_id, limit=100)

    month_start = utc_now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    month_usage = [r for r in usage if r.created_at >= month_start]
    workflow_counts: dict[str, int] = {}
    for record in month_usage:
        wf = record.workflow or "unknown"
        workflow_counts[wf] = workflow_counts.get(wf, 0) + 1

    video_this_month = sum(
        1 for r in month_usage if r.operation == "veo_video"
    )

    return {
        "enabled": credits_enabled(),
        "subscription": sub.to_dict() if sub else None,
        "plan": plan.to_dict(),
        "balance": balance.balance if balance else 0,
        "video_used_this_month": video_this_month,
        "video_limit_this_month": plan.max_video_per_month if plan.video_allowed else 0,
        "workflow_counts_this_month": workflow_counts,
        "credit_estimates": WORKFLOW_CREDIT_ESTIMATES,
        "recent_transactions": [t.to_dict() for t in transactions],
    }


def admin_adjust_credits(
    user_id: str,
    *,
    delta: int,
    note: str | None,
    admin_uid: str,
) -> dict[str, Any]:
    if delta == 0:
        raise ValueError("delta must be non-zero")

    ensure_user_billing(user_id)
    balance = _apply_credit_delta(
        user_id,
        delta=delta,
        reason="admin_adjust",
        note=note or f"Adjusted by admin {admin_uid}",
    )
    return {"balance": balance.balance}


def admin_change_plan(user_id: str, *, plan_id: str, admin_uid: str) -> dict[str, Any]:
    plan = get_plan(plan_id)
    if not plan:
        raise ValueError(f"Unknown plan: {plan_id}")

    ensure_user_billing(user_id)
    store = get_store()
    sub = store.get_subscription(user_id)
    if not sub:
        period_start, period_end = _month_period()
        sub = Subscription(
            user_id=user_id,
            plan_id=plan_id,
            status="active",
            current_period_start=period_start,
            current_period_end=period_end,
        )
    else:
        sub.plan_id = plan_id
        sub.updated_at = utc_now()

    store.upsert_subscription(sub)
    logger.info("Admin %s changed user %s plan to %s", admin_uid, user_id, plan_id)
    return {"plan_id": plan_id, "plan": plan.to_dict()}
