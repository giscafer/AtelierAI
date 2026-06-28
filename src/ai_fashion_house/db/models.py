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
