"""Data models for user system collections."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class UserProfile:
    uid: str
    email: str
    display_name: str = ""
    avatar_url: str | None = None
    role: str = "user"
    status: str = "active"
    created_at: datetime = field(default_factory=utc_now)
    last_login_at: datetime | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "uid": self.uid,
            "email": self.email,
            "display_name": self.display_name,
            "avatar_url": self.avatar_url,
            "role": self.role,
            "status": self.status,
            "created_at": self.created_at.isoformat(),
            "last_login_at": self.last_login_at.isoformat() if self.last_login_at else None,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> UserProfile:
        created = data.get("created_at")
        last_login = data.get("last_login_at")
        return cls(
            uid=data["uid"],
            email=data.get("email", ""),
            display_name=data.get("display_name", ""),
            avatar_url=data.get("avatar_url"),
            role=data.get("role", "user"),
            status=data.get("status", "active"),
            created_at=datetime.fromisoformat(created) if isinstance(created, str) else utc_now(),
            last_login_at=datetime.fromisoformat(last_login) if isinstance(last_login, str) else None,
        )


@dataclass
class AuditEvent:
    id: str
    user_id: str | None
    event_type: str
    workflow: str | None = None
    session_id: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    ip_hash: str | None = None
    created_at: datetime = field(default_factory=utc_now)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "event_type": self.event_type,
            "workflow": self.workflow,
            "session_id": self.session_id,
            "metadata": self.metadata,
            "ip_hash": self.ip_hash,
            "created_at": self.created_at.isoformat(),
        }


@dataclass
class UsageRecord:
    id: str
    user_id: str
    workflow: str
    operation: str
    quantity: int
    estimated_cost_usd: float
    session_id: str | None = None
    credits_charged: int = 0
    created_at: datetime = field(default_factory=utc_now)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "session_id": self.session_id,
            "workflow": self.workflow,
            "operation": self.operation,
            "quantity": self.quantity,
            "estimated_cost_usd": self.estimated_cost_usd,
            "credits_charged": self.credits_charged,
            "created_at": self.created_at.isoformat(),
        }


@dataclass
class PlanConfig:
    plan_id: str
    name: str
    monthly_credits: int
    video_allowed: bool
    max_video_per_month: int
    price_usd_monthly: float | None = None
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "plan_id": self.plan_id,
            "name": self.name,
            "monthly_credits": self.monthly_credits,
            "video_allowed": self.video_allowed,
            "max_video_per_month": self.max_video_per_month,
            "price_usd_monthly": self.price_usd_monthly,
            "description": self.description,
        }


@dataclass
class Subscription:
    user_id: str
    plan_id: str
    status: str = "active"
    stripe_sub_id: str | None = None
    current_period_start: datetime | None = None
    current_period_end: datetime | None = None
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)

    def to_dict(self) -> dict[str, Any]:
        return {
            "user_id": self.user_id,
            "plan_id": self.plan_id,
            "status": self.status,
            "stripe_sub_id": self.stripe_sub_id,
            "current_period_start": (
                self.current_period_start.isoformat() if self.current_period_start else None
            ),
            "current_period_end": (
                self.current_period_end.isoformat() if self.current_period_end else None
            ),
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Subscription:
        def _parse_dt(key: str) -> datetime | None:
            raw = data.get(key)
            return datetime.fromisoformat(raw) if isinstance(raw, str) else None

        created = data.get("created_at")
        updated = data.get("updated_at")
        return cls(
            user_id=data["user_id"],
            plan_id=data.get("plan_id", "free"),
            status=data.get("status", "active"),
            stripe_sub_id=data.get("stripe_sub_id"),
            current_period_start=_parse_dt("current_period_start"),
            current_period_end=_parse_dt("current_period_end"),
            created_at=datetime.fromisoformat(created) if isinstance(created, str) else utc_now(),
            updated_at=datetime.fromisoformat(updated) if isinstance(updated, str) else utc_now(),
        )


@dataclass
class CreditBalance:
    user_id: str
    balance: int = 0
    updated_at: datetime = field(default_factory=utc_now)

    def to_dict(self) -> dict[str, Any]:
        return {
            "user_id": self.user_id,
            "balance": self.balance,
            "updated_at": self.updated_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CreditBalance:
        updated = data.get("updated_at")
        return cls(
            user_id=data["user_id"],
            balance=int(data.get("balance", 0)),
            updated_at=datetime.fromisoformat(updated) if isinstance(updated, str) else utc_now(),
        )


@dataclass
class CreditTransaction:
    id: str
    user_id: str
    delta: int
    reason: str
    usage_id: str | None = None
    note: str | None = None
    created_at: datetime = field(default_factory=utc_now)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "delta": self.delta,
            "reason": self.reason,
            "usage_id": self.usage_id,
            "note": self.note,
            "created_at": self.created_at.isoformat(),
        }


@dataclass
class FeedbackItem:
    id: str
    user_id: str | None
    email: str | None
    category: str
    title: str
    body: str
    status: str = "open"
    admin_note: str | None = None
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "email": self.email,
            "category": self.category,
            "title": self.title,
            "body": self.body,
            "status": self.status,
            "admin_note": self.admin_note,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }
