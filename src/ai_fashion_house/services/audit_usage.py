"""Audit and usage recording helpers."""

from __future__ import annotations

import logging
from typing import Any

from ai_fashion_house.db.store import get_store, new_audit_event, new_usage_record
from ai_fashion_house.web.auth import AuthUser

logger = logging.getLogger(__name__)

# Rough cost estimates (USD) from USER_SYSTEM_DESIGN.md
COST_FLASH_TEXT = 0.02
COST_FLASH_IMAGE = 0.039
COST_VEO_SECOND = 0.40
DEFAULT_VEO_SECONDS = 8


def record_auth_event(user: AuthUser | None, event_type: str, *, ip_hash: str | None = None) -> None:
    store = get_store()
    store.record_audit(
        new_audit_event(
            user_id=user.uid if user else None,
            event_type=event_type,
            ip_hash=ip_hash,
        )
    )


def record_workflow_start(
    user: AuthUser,
    *,
    workflow: str,
    job_id: str,
    session_id: str | None = None,
    phase: str | None = None,
    ip_hash: str | None = None,
) -> None:
    metadata: dict[str, Any] = {"job_id": job_id}
    if phase:
        metadata["phase"] = phase
    get_store().record_audit(
        new_audit_event(
            user_id=user.uid,
            event_type="workflow.start",
            workflow=workflow,
            session_id=session_id,
            metadata=metadata,
            ip_hash=ip_hash,
        )
    )


def record_workflow_complete(
    user_id: str,
    *,
    workflow: str,
    job_id: str,
    status: str = "success",
    session_id: str | None = None,
    phase: str | None = None,
    is_video: bool = False,
) -> None:
    from ai_fashion_house.services.billing import get_job_charge_amount, refund_job_charge

    metadata: dict[str, Any] = {"job_id": job_id, "status": status}
    if phase:
        metadata["phase"] = phase
    if is_video:
        metadata["is_video"] = True
    get_store().record_audit(
        new_audit_event(
            user_id=user_id,
            event_type="workflow.complete",
            workflow=workflow,
            session_id=session_id,
            metadata=metadata,
        )
    )

    if status != "success":
        refund_job_charge(user_id, job_id)
        return

    credits_charged = get_job_charge_amount(user_id, job_id)
    _record_workflow_usage(
        user_id,
        workflow,
        phase=phase,
        status=status,
        is_video=is_video,
        session_id=session_id,
        credits_charged=credits_charged,
    )


def refund_workflow_job(user_id: str | None, job_id: str) -> None:
    """Refund pre-charged credits when a workflow exits without record_workflow_complete."""
    if not user_id:
        return
    from ai_fashion_house.services.billing import refund_job_charge

    refund_job_charge(user_id, job_id)


def record_library_event(
    user: AuthUser,
    event_type: str,
    *,
    item_id: str | None = None,
    ip_hash: str | None = None,
) -> None:
    metadata = {"item_id": item_id} if item_id else {}
    get_store().record_audit(
        new_audit_event(
            user_id=user.uid,
            event_type=event_type,
            workflow="library",
            metadata=metadata,
            ip_hash=ip_hash,
        )
    )


def _record_workflow_usage(
    user_id: str,
    workflow: str,
    *,
    phase: str | None,
    status: str,
    is_video: bool,
    session_id: str | None,
    credits_charged: int = 0,
) -> None:
    if status != "success":
        return

    store = get_store()
    records = []

    if is_video or phase == "video" or workflow in ("library_video",):
        seconds = DEFAULT_VEO_SECONDS
        records.append(
            new_usage_record(
                user_id=user_id,
                workflow=workflow if workflow != "library_video" else "library",
                operation="veo_video",
                quantity=seconds,
                estimated_cost_usd=seconds * COST_VEO_SECOND,
                session_id=session_id,
                credits_charged=credits_charged,
            )
        )
        if workflow == "fabric_weaver":
            records.append(
                new_usage_record(
                    user_id=user_id,
                    workflow=workflow,
                    operation="flash_text",
                    quantity=1,
                    estimated_cost_usd=COST_FLASH_TEXT,
                    session_id=session_id,
                )
            )
    elif workflow == "start_design" or workflow == "marketing":
        records.append(
            new_usage_record(
                user_id=user_id,
                workflow="marketing",
                operation="workflow",
                quantity=1,
                estimated_cost_usd=COST_FLASH_TEXT * 3 + COST_FLASH_IMAGE,
                session_id=session_id,
                credits_charged=credits_charged,
            )
        )
    elif workflow == "fabric_weaver" and phase == "pattern_variations":
        records.append(
            new_usage_record(
                user_id=user_id,
                workflow=workflow,
                operation="workflow",
                quantity=1,
                estimated_cost_usd=COST_FLASH_TEXT + COST_FLASH_IMAGE,
                session_id=session_id,
                credits_charged=credits_charged,
            )
        )
    elif workflow == "fabric_weaver" and phase == "garment_cad":
        records.append(
            new_usage_record(
                user_id=user_id,
                workflow=workflow,
                operation="workflow",
                quantity=1,
                estimated_cost_usd=COST_FLASH_TEXT + COST_FLASH_IMAGE,
                session_id=session_id,
                credits_charged=credits_charged,
            )
        )
    elif workflow == "fabric_weaver" and phase != "video":
        records.append(
            new_usage_record(
                user_id=user_id,
                workflow=workflow,
                operation="workflow",
                quantity=1,
                estimated_cost_usd=COST_FLASH_TEXT + COST_FLASH_IMAGE * 2,
                session_id=session_id,
                credits_charged=credits_charged,
            )
        )
    elif workflow == "garment_three_view":
        records.append(
            new_usage_record(
                user_id=user_id,
                workflow=workflow,
                operation="flash_image",
                quantity=2,
                estimated_cost_usd=COST_FLASH_IMAGE * 2,
                session_id=session_id,
                credits_charged=credits_charged,
            )
        )

    for record in records:
        store.record_usage(record)
        logger.debug("Recorded usage %s for user %s", record.operation, user_id)
