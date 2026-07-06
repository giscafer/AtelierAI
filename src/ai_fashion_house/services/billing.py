"""Credits and subscription plans (A4 — pre-charge before workflows)."""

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

# 1 credit ≈ $0.01 user-side value — see docs/BILLING_CREDITS_OPS.md
_DEFAULT_CREDITS_START_DESIGN = 35
_DEFAULT_CREDITS_FABRIC_WEAVER_IMAGES = 20
_DEFAULT_CREDITS_FABRIC_WEAVER_TRY_ON = 35
_DEFAULT_CREDITS_FABRIC_WEAVER_TRY_ON_FROM_FABRIC = 50
_DEFAULT_CREDITS_FABRIC_WEAVER_PATTERN_VARIATIONS = 15
_DEFAULT_CREDITS_FABRIC_WEAVER_GARMENT_CAD = 30
_DEFAULT_CREDITS_GARMENT_THREE_VIEW = 15
_DEFAULT_CREDITS_VIDEO = 450


def _env_credit(name: str, default: int) -> int:
    raw = os.getenv(name, str(default))
    try:
        return max(0, int(raw))
    except ValueError:
        logger.warning("Invalid %s=%r, using default %s", name, raw, default)
        return default


def get_workflow_credit_estimates() -> dict[str, int]:
    """Load per-workflow credit costs from env (re-read on each call for tests/runtime)."""
    start_design = _env_credit("BILLING_CREDITS_START_DESIGN", _DEFAULT_CREDITS_START_DESIGN)
    fabric_images = _env_credit("BILLING_CREDITS_FABRIC_WEAVER_IMAGES", _DEFAULT_CREDITS_FABRIC_WEAVER_IMAGES)
    fabric_try_on = _env_credit(
        "BILLING_CREDITS_FABRIC_WEAVER_TRY_ON",
        _DEFAULT_CREDITS_FABRIC_WEAVER_TRY_ON,
    )
    fabric_try_on_from_fabric = _env_credit(
        "BILLING_CREDITS_FABRIC_WEAVER_TRY_ON_FROM_FABRIC",
        _DEFAULT_CREDITS_FABRIC_WEAVER_TRY_ON_FROM_FABRIC,
    )
    fabric_pattern_variations = _env_credit(
        "BILLING_CREDITS_FABRIC_WEAVER_PATTERN_VARIATIONS",
        _DEFAULT_CREDITS_FABRIC_WEAVER_PATTERN_VARIATIONS,
    )
    fabric_garment_cad = _env_credit(
        "BILLING_CREDITS_FABRIC_WEAVER_GARMENT_CAD",
        _DEFAULT_CREDITS_FABRIC_WEAVER_GARMENT_CAD,
    )
    garment_three_view = _env_credit("BILLING_CREDITS_GARMENT_THREE_VIEW", _DEFAULT_CREDITS_GARMENT_THREE_VIEW)
    video = _env_credit("BILLING_CREDITS_VIDEO", _DEFAULT_CREDITS_VIDEO)
    return {
        "start_design": start_design,
        "marketing": start_design,
        "fabric_weaver:images": fabric_images,
        "fabric_weaver:try_on": fabric_try_on,
        "fabric_weaver:try_on_from_fabric": fabric_try_on_from_fabric,
        "fabric_weaver:pattern_variations": fabric_pattern_variations,
        "fabric_weaver:garment_cad": fabric_garment_cad,
        "fabric_weaver:video": video,
        "library_video": video,
        "garment_three_view": garment_three_view,
    }


def get_credit_estimate_catalog() -> list[dict[str, Any]]:
    estimates = get_workflow_credit_estimates()
    video = estimates["fabric_weaver:video"]
    return [
        {"id": "start_design", "credits": estimates["start_design"]},
        {"id": "fabric_weaver:images", "credits": estimates["fabric_weaver:images"]},
        {"id": "fabric_weaver:try_on", "credits": estimates["fabric_weaver:try_on"]},
        {
            "id": "fabric_weaver:try_on_from_fabric",
            "credits": estimates["fabric_weaver:try_on_from_fabric"],
        },
        {
            "id": "fabric_weaver:pattern_variations",
            "credits": estimates["fabric_weaver:pattern_variations"],
        },
        {
            "id": "fabric_weaver:garment_cad",
            "credits": estimates["fabric_weaver:garment_cad"],
        },
        {"id": "garment_three_view", "credits": estimates["garment_three_view"]},
        {"id": "video", "credits": video, "covers": ("fabric_weaver:video", "library_video")},
    ]


# Backward-compatible module-level view (defaults at import; prefer get_workflow_credit_estimates())
WORKFLOW_CREDIT_ESTIMATES: dict[str, int] = get_workflow_credit_estimates()
CREDIT_ESTIMATE_CATALOG: tuple[dict[str, Any], ...] = tuple(get_credit_estimate_catalog())

DEFAULT_PLANS: dict[str, PlanConfig] = {
    "free": PlanConfig(
        plan_id="free",
        name="Free",
        monthly_credits=0,
        video_allowed=False,
        max_video_per_month=0,
        price_usd_monthly=0.0,
        description="Approx. 2 Design Studio runs or 1 Panorama Weaver; no video",
    ),
    "studio": PlanConfig(
        plan_id="studio",
        name="Studio",
        monthly_credits=500,
        video_allowed=True,
        max_video_per_month=1,
        price_usd_monthly=49.0,
        description="Full workflow access; includes 1 video/month",
    ),
    "team": PlanConfig(
        plan_id="team",
        name="Team",
        monthly_credits=2000,
        video_allowed=True,
        max_video_per_month=5,
        price_usd_monthly=149.0,
        description="3 seats; includes 5 videos/month",
    ),
    "enterprise": PlanConfig(
        plan_id="enterprise",
        name="Enterprise",
        monthly_credits=0,
        video_allowed=True,
        max_video_per_month=999,
        price_usd_monthly=None,
        description="Custom credits & SSO; contact sales",
    ),
}

# admin / super_admin 享有顶配套餐权益（不修改库内 subscription 记录）
STAFF_TOP_PLAN_ID = "enterprise"


def credits_enabled() -> bool:
    return os.getenv("CREDITS_ENABLED", "").lower() in ("1", "true", "yes")


def signup_credits() -> int:
    raw = os.getenv("BILLING_SIGNUP_CREDITS", "50")
    try:
        return max(0, int(raw))
    except ValueError:
        return 50


def billing_contact_email() -> str:
    return os.getenv("BILLING_CONTACT_EMAIL", "support@example.com").strip()


class VideoNotAllowedError(ValueError):
    """Raised when the user's plan does not include video generation."""


class InsufficientCreditsError(ValueError):
    """Raised when the user cannot afford a workflow."""


def _workflow_activity_key(
    workflow: str,
    phase: str | None = None,
    *,
    try_on_from_fabric: bool | None = None,
) -> str:
    if phase == "video" or workflow in ("library_video",):
        if workflow == "fabric_weaver":
            return "fabric_weaver:video"
        return "library_video"
    if workflow == "fabric_weaver" and phase == "pattern_variations":
        return "fabric_weaver:pattern_variations"
    if workflow == "fabric_weaver" and phase == "garment_cad":
        return "fabric_weaver:garment_cad"
    if workflow == "fabric_weaver" and phase == "try_on":
        if try_on_from_fabric:
            return "fabric_weaver:try_on_from_fabric"
        return "fabric_weaver:try_on"
    if workflow == "fabric_weaver":
        return "fabric_weaver:images"
    if workflow == "marketing":
        return "start_design"
    return workflow


def _job_charge_note(
    job_id: str,
    workflow: str,
    phase: str | None,
    *,
    try_on_from_fabric: bool | None = None,
) -> str:
    return f"job:{job_id}|{_workflow_activity_key(workflow, phase, try_on_from_fabric=try_on_from_fabric)}"


def _job_refund_note(job_id: str, workflow_key: str) -> str:
    return f"refund:job:{job_id}|{workflow_key}"


def _parse_charge_note(note: str | None) -> tuple[str | None, str | None]:
    if not note or not note.startswith("job:"):
        return None, None
    rest = note[4:]
    if "|" in rest:
        job_id, workflow_key = rest.split("|", 1)
        return job_id, workflow_key
    return rest, None


def _parse_refund_note(note: str | None) -> tuple[str | None, str | None]:
    if not note or not note.startswith("refund:job:"):
        return None, None
    rest = note[len("refund:job:") :]
    if "|" in rest:
        job_id, workflow_key = rest.split("|", 1)
        return job_id, workflow_key
    return rest, None


def _find_charge_workflow_key(user_id: str, job_id: str) -> str | None:
    for tx in get_store().list_credit_transactions(user_id=user_id, limit=200):
        if tx.reason != "usage_charge":
            continue
        parsed_job, workflow_key = _parse_charge_note(tx.note)
        if parsed_job == job_id:
            return workflow_key
    return None


def _activity_label_key(workflow_key: str | None) -> str | None:
    """Map internal workflow key to UI catalog id where they differ."""
    if not workflow_key:
        return None
    if workflow_key in ("fabric_weaver:video", "library_video"):
        return "video"
    if workflow_key == "fabric_weaver:images":
        return "fabric_weaver:images"
    if workflow_key == "fabric_weaver:pattern_variations":
        return "fabric_weaver:pattern_variations"
    if workflow_key == "fabric_weaver:try_on":
        return "fabric_weaver:try_on"
    if workflow_key == "fabric_weaver:try_on_from_fabric":
        return "fabric_weaver:try_on_from_fabric"
    return workflow_key


def build_credit_activity(transactions: list[CreditTransaction]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for tx in transactions:
        workflow_key: str | None = None
        if tx.reason == "usage_charge":
            _, workflow_key = _parse_charge_note(tx.note)
        elif tx.reason == "usage_refund":
            _, workflow_key = _parse_refund_note(tx.note)
            if not workflow_key:
                job_id, _ = _parse_refund_note(tx.note)
                if job_id:
                    workflow_key = _find_charge_workflow_key(tx.user_id, job_id)

        items.append(
            {
                "id": tx.id,
                "delta": tx.delta,
                "reason": tx.reason,
                "workflow_key": workflow_key,
                "label_key": _activity_label_key(workflow_key),
                "created_at": tx.created_at.isoformat(),
            }
        )
    return items


def assert_video_workflow_allowed(user_id: str) -> None:
    """Ensure the user's subscription includes video workflows."""
    if not credits_enabled():
        return

    ensure_user_billing(user_id)
    plan = get_effective_plan(user_id)
    if not plan.video_allowed:
        raise VideoNotAllowedError("当前套餐不含视频生成功能，请升级套餐。")


def list_plans() -> list[PlanConfig]:
    return list(DEFAULT_PLANS.values())


def get_plan(plan_id: str) -> PlanConfig | None:
    return DEFAULT_PLANS.get(plan_id)


def is_staff_user(user_id: str) -> bool:
    """True for admin / super_admin — staff get top plan and no credit charges."""
    user = get_store().get_user(user_id)
    return user is not None and user.role in ("admin", "super_admin")


def get_effective_plan(user_id: str) -> PlanConfig:
    """Resolved plan for entitlements and UI (staff → enterprise)."""
    if is_staff_user(user_id):
        return get_plan(STAFF_TOP_PLAN_ID) or DEFAULT_PLANS["enterprise"]
    store = get_store()
    sub = store.get_subscription(user_id)
    plan_id = sub.plan_id if sub else "free"
    return get_plan(plan_id) or DEFAULT_PLANS["free"]


def estimate_workflow_credits(
    *,
    workflow: str,
    phase: str | None = None,
    try_on_from_fabric: bool | None = None,
) -> int:
    estimates = get_workflow_credit_estimates()
    if phase == "video" or workflow in ("library_video",):
        if workflow == "fabric_weaver":
            return estimates["fabric_weaver:video"]
        return estimates["library_video"]
    if workflow == "fabric_weaver" and phase == "pattern_variations":
        return estimates["fabric_weaver:pattern_variations"]
    if workflow == "fabric_weaver" and phase == "garment_cad":
        return estimates["fabric_weaver:garment_cad"]
    if workflow == "fabric_weaver" and phase == "try_on":
        if try_on_from_fabric:
            return estimates["fabric_weaver:try_on_from_fabric"]
        return estimates["fabric_weaver:try_on"]
    if workflow == "fabric_weaver":
        return estimates["fabric_weaver:images"]
    if workflow in estimates:
        return estimates[workflow]
    return 0


def get_credit_balance(user_id: str) -> int:
    ensure_user_billing(user_id)
    balance = get_store().get_credit_balance(user_id)
    return balance.balance if balance else 0


def assert_sufficient_credits(
    user_id: str,
    *,
    workflow: str,
    phase: str | None = None,
    try_on_from_fabric: bool | None = None,
) -> int:
    """Return required credits or raise if balance is too low."""
    if not credits_enabled():
        return 0

    if is_staff_user(user_id):
        return 0

    required = estimate_workflow_credits(
        workflow=workflow,
        phase=phase,
        try_on_from_fabric=try_on_from_fabric,
    )
    if required <= 0:
        return 0

    balance = get_credit_balance(user_id)
    if balance < required:
        raise InsufficientCreditsError(
            f"积分不足：本次需要 {required} 积分，当前余额 {balance}。请升级套餐或联系管理员。"
        )
    return required


def charge_workflow_credits(
    user_id: str,
    *,
    workflow: str,
    phase: str | None,
    job_id: str,
    try_on_from_fabric: bool | None = None,
) -> int:
    """Pre-charge credits when a workflow job starts. Returns amount charged."""
    if not credits_enabled():
        return 0

    if is_staff_user(user_id):
        return 0

    amount = estimate_workflow_credits(
        workflow=workflow,
        phase=phase,
        try_on_from_fabric=try_on_from_fabric,
    )
    if amount <= 0:
        return 0

    balance = get_credit_balance(user_id)
    if balance < amount:
        raise InsufficientCreditsError(
            f"积分不足：本次需要 {amount} 积分，当前余额 {balance}。请升级套餐或联系管理员。"
        )

    _apply_credit_delta(
        user_id,
        delta=-amount,
        reason="usage_charge",
        note=_job_charge_note(
            job_id,
            workflow,
            phase,
            try_on_from_fabric=try_on_from_fabric,
        ),
    )
    logger.info(
        "Charged %s credits to user %s for job %s (%s phase=%s)",
        amount,
        user_id,
        job_id,
        workflow,
        phase,
    )
    return amount


def get_job_charge_amount(user_id: str, job_id: str) -> int:
    if not credits_enabled():
        return 0

    for tx in get_store().list_credit_transactions(user_id=user_id, limit=100):
        if tx.reason != "usage_charge" or tx.delta >= 0:
            continue
        parsed_job, _ = _parse_charge_note(tx.note)
        if parsed_job == job_id:
            return -tx.delta
    return 0


def refund_job_charge(user_id: str, job_id: str) -> int:
    """Refund a pre-charge when the workflow did not succeed. Returns refunded amount."""
    if not credits_enabled():
        return 0

    store = get_store()
    refund_note_prefix = f"refund:job:{job_id}"

    for tx in store.list_credit_transactions(user_id=user_id, limit=100):
        if tx.reason == "usage_refund" and tx.note and tx.note.startswith(refund_note_prefix):
            return 0

    for tx in store.list_credit_transactions(user_id=user_id, limit=100):
        if tx.reason != "usage_charge" or tx.delta >= 0:
            continue
        parsed_job, workflow_key = _parse_charge_note(tx.note)
        if parsed_job != job_id:
            continue
        amount = -tx.delta
        wf_key = workflow_key or "unknown"
        _apply_credit_delta(
            user_id,
            delta=amount,
            reason="usage_refund",
            note=_job_refund_note(job_id, wf_key),
        )
        logger.info("Refunded %s credits to user %s for failed job %s", amount, user_id, job_id)
        return amount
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
        initial = signup_credits()
        store.set_credit_balance(CreditBalance(user_id=user_id, balance=0))
        if initial > 0:
            _apply_credit_delta(
                user_id,
                delta=initial,
                reason="signup_grant",
                note=f"Signup grant ({initial} credits)",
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


def _grant_subscription_credits(
    user_id: str,
    plan: PlanConfig,
    *,
    note: str | None = None,
) -> bool:
    """Grant plan credits on subscribe or billing-period renewal."""
    if plan.monthly_credits <= 0:
        return False

    _apply_credit_delta(
        user_id,
        delta=plan.monthly_credits,
        reason="subscription_grant",
        note=note or f"Subscription {plan.name} credits",
    )
    logger.info(
        "Granted %s credits to user %s (plan=%s)",
        plan.monthly_credits,
        user_id,
        plan.plan_id,
    )
    return True


def ensure_monthly_grant(user_id: str) -> bool:
    """Grant plan credits when subscription billing period rolls over. Returns True if granted."""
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
    period_start, new_end = _next_month_period(now)
    sub.current_period_start = period_start
    sub.current_period_end = new_end
    sub.updated_at = now
    store.upsert_subscription(sub)

    if not plan or plan.monthly_credits <= 0:
        return False

    return _grant_subscription_credits(
        user_id,
        plan,
        note=f"Subscription {plan.name} renewal",
    )


def get_user_billing_summary(user_id: str) -> dict[str, Any]:
    store = get_store()
    ensure_user_billing(user_id)
    ensure_monthly_grant(user_id)

    sub = store.get_subscription(user_id)
    balance = store.get_credit_balance(user_id)
    plan = get_effective_plan(user_id)
    transactions = store.list_credit_transactions(user_id=user_id, limit=50)
    usage = store.list_usage_records(user_id=user_id, limit=100)

    month_start = utc_now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    month_usage = [r for r in usage if r.created_at >= month_start]

    video_this_month = sum(
        1 for r in month_usage if r.operation in ("fal_video", "veo_video")
    )

    return {
        "enabled": credits_enabled(),
        "contact_email": billing_contact_email(),
        "subscription": sub.to_dict() if sub else None,
        "plan": plan.to_dict(),
        "staff_plan_override": is_staff_user(user_id),
        "balance": balance.balance if balance else 0,
        "video_used_this_month": video_this_month,
        "video_limit_this_month": plan.max_video_per_month if plan.video_allowed else 0,
        "credit_estimates": get_workflow_credit_estimates(),
        "credit_estimate_catalog": get_credit_estimate_catalog(),
        "credit_activity": build_credit_activity(transactions),
        "recent_transactions": [t.to_dict() for t in transactions],
    }


def get_user_billing_brief(user_id: str) -> dict[str, Any] | None:
    """Lightweight billing snapshot for admin user lists."""
    if not credits_enabled():
        return None

    ensure_user_billing(user_id)
    store = get_store()
    sub = store.get_subscription(user_id)
    balance = store.get_credit_balance(user_id)
    plan = get_effective_plan(user_id)
    return {
        "plan_id": plan.plan_id,
        "plan_name": plan.name,
        "balance": balance.balance if balance else 0,
        "staff_plan_override": is_staff_user(user_id),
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
    old_plan_id = sub.plan_id if sub else "free"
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
    if plan_id != old_plan_id:
        _grant_subscription_credits(
            user_id,
            plan,
            note=f"Subscription {plan.name} activated",
        )
    logger.info("Admin %s changed user %s plan to %s", admin_uid, user_id, plan_id)
    return {"plan_id": plan_id, "plan": plan.to_dict()}
