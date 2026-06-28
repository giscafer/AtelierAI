"""Abstract store with Firestore and in-memory implementations."""

from __future__ import annotations

import hashlib
import os
import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone
from typing import Any

from ai_fashion_house.db.models import AuditEvent, FeedbackItem, UsageRecord, UserProfile, utc_now

FEEDBACK_RATE_LIMIT = 5
FEEDBACK_RATE_WINDOW_HOURS = 1


class DataStore(ABC):
    @abstractmethod
    def get_user(self, uid: str) -> UserProfile | None: ...

    @abstractmethod
    def upsert_user(self, profile: UserProfile) -> UserProfile: ...

    @abstractmethod
    def list_users(self, *, limit: int = 100) -> list[UserProfile]: ...

    @abstractmethod
    def record_audit(self, event: AuditEvent) -> AuditEvent: ...

    @abstractmethod
    def list_audit_events(
        self,
        *,
        user_id: str | None = None,
        event_type: str | None = None,
        limit: int = 100,
    ) -> list[AuditEvent]: ...

    @abstractmethod
    def record_usage(self, record: UsageRecord) -> UsageRecord: ...

    @abstractmethod
    def list_usage_records(
        self,
        *,
        user_id: str | None = None,
        workflow: str | None = None,
        limit: int = 200,
    ) -> list[UsageRecord]: ...

    @abstractmethod
    def create_feedback(self, item: FeedbackItem) -> FeedbackItem: ...

    @abstractmethod
    def list_feedback(
        self,
        *,
        user_id: str | None = None,
        status: str | None = None,
        limit: int = 100,
    ) -> list[FeedbackItem]: ...

    @abstractmethod
    def update_feedback(self, feedback_id: str, **fields: Any) -> FeedbackItem | None: ...

    @abstractmethod
    def count_recent_feedback(self, user_id: str, hours: int = FEEDBACK_RATE_WINDOW_HOURS) -> int: ...

    @abstractmethod
    def dashboard_stats(self) -> dict[str, Any]: ...


class MemoryStore(DataStore):
    """In-process store for tests and AUTH_DISABLED local dev."""

    def __init__(self) -> None:
        self._users: dict[str, UserProfile] = {}
        self._audit: list[AuditEvent] = []
        self._usage: list[UsageRecord] = []
        self._feedback: dict[str, FeedbackItem] = {}

    def get_user(self, uid: str) -> UserProfile | None:
        return self._users.get(uid)

    def upsert_user(self, profile: UserProfile) -> UserProfile:
        self._users[profile.uid] = profile
        return profile

    def list_users(self, *, limit: int = 100) -> list[UserProfile]:
        users = sorted(self._users.values(), key=lambda u: u.created_at, reverse=True)
        return users[:limit]

    def record_audit(self, event: AuditEvent) -> AuditEvent:
        self._audit.append(event)
        return event

    def list_audit_events(
        self,
        *,
        user_id: str | None = None,
        event_type: str | None = None,
        limit: int = 100,
    ) -> list[AuditEvent]:
        items = self._audit
        if user_id:
            items = [e for e in items if e.user_id == user_id]
        if event_type:
            items = [e for e in items if e.event_type == event_type]
        items = sorted(items, key=lambda e: e.created_at, reverse=True)
        return items[:limit]

    def record_usage(self, record: UsageRecord) -> UsageRecord:
        self._usage.append(record)
        return record

    def list_usage_records(
        self,
        *,
        user_id: str | None = None,
        workflow: str | None = None,
        limit: int = 200,
    ) -> list[UsageRecord]:
        items = self._usage
        if user_id:
            items = [r for r in items if r.user_id == user_id]
        if workflow:
            items = [r for r in items if r.workflow == workflow]
        items = sorted(items, key=lambda r: r.created_at, reverse=True)
        return items[:limit]

    def create_feedback(self, item: FeedbackItem) -> FeedbackItem:
        self._feedback[item.id] = item
        return item

    def list_feedback(
        self,
        *,
        user_id: str | None = None,
        status: str | None = None,
        limit: int = 100,
    ) -> list[FeedbackItem]:
        items = list(self._feedback.values())
        if user_id:
            items = [f for f in items if f.user_id == user_id]
        if status:
            items = [f for f in items if f.status == status]
        items = sorted(items, key=lambda f: f.created_at, reverse=True)
        return items[:limit]

    def update_feedback(self, feedback_id: str, **fields: Any) -> FeedbackItem | None:
        item = self._feedback.get(feedback_id)
        if not item:
            return None
        for key, value in fields.items():
            if hasattr(item, key) and value is not None:
                setattr(item, key, value)
        item.updated_at = utc_now()
        return item

    def count_recent_feedback(self, user_id: str, hours: int = FEEDBACK_RATE_WINDOW_HOURS) -> int:
        cutoff = utc_now() - timedelta(hours=hours)
        return sum(
            1
            for f in self._feedback.values()
            if f.user_id == user_id and f.created_at >= cutoff
        )

    def dashboard_stats(self) -> dict[str, Any]:
        now = utc_now()
        day_ago = now - timedelta(days=1)
        week_ago = now - timedelta(days=7)

        def _in_window(events: list[AuditEvent], since: datetime) -> list[AuditEvent]:
            return [e for e in events if e.created_at >= since]

        today_completes = [
            e for e in _in_window(self._audit, day_ago) if e.event_type == "workflow.complete"
        ]
        workflow_counts: dict[str, int] = {}
        for e in today_completes:
            wf = e.workflow or "unknown"
            workflow_counts[wf] = workflow_counts.get(wf, 0) + 1

        total_cost = sum(r.estimated_cost_usd for r in self._usage)
        video_count = sum(1 for r in self._usage if r.operation == "veo_video")
        image_count = sum(r.quantity for r in self._usage if r.operation == "flash_image")

        active_users = {
            e.user_id for e in self._audit if e.user_id and e.created_at >= week_ago
        }

        return {
            "total_users": len(self._users),
            "dau": len({e.user_id for e in _in_window(self._audit, day_ago) if e.user_id}),
            "wau": len(active_users),
            "today_workflow_completes": len(today_completes),
            "workflow_counts_today": workflow_counts,
            "total_estimated_cost_usd": round(total_cost, 4),
            "image_count": image_count,
            "video_count": video_count,
            "top_users": _top_users_by_usage(self._usage, limit=10),
        }


def _top_users_by_usage(records: list[UsageRecord], *, limit: int) -> list[dict[str, Any]]:
    totals: dict[str, float] = {}
    for r in records:
        totals[r.user_id] = totals.get(r.user_id, 0.0) + r.estimated_cost_usd
    ranked = sorted(totals.items(), key=lambda x: x[1], reverse=True)[:limit]
    return [{"user_id": uid, "estimated_cost_usd": round(cost, 4)} for uid, cost in ranked]


class FirestoreStore(DataStore):
    """Production Firestore backend."""

    USERS = "users"
    AUDIT = "audit_events"
    USAGE = "usage_records"
    FEEDBACK = "feedback"

    def __init__(self) -> None:
        from google.cloud import firestore

        project = os.getenv("FIREBASE_PROJECT_ID") or os.getenv("GOOGLE_CLOUD_PROJECT")
        database = os.getenv("FIRESTORE_DATABASE_ID", "(default)")
        self._db = firestore.Client(project=project, database=database)

    def get_user(self, uid: str) -> UserProfile | None:
        doc = self._db.collection(self.USERS).document(uid).get()
        if not doc.exists:
            return None
        data = doc.to_dict() or {}
        data["uid"] = uid
        return UserProfile.from_dict(data)

    def upsert_user(self, profile: UserProfile) -> UserProfile:
        self._db.collection(self.USERS).document(profile.uid).set(profile.to_dict(), merge=True)
        return profile

    def list_users(self, *, limit: int = 100) -> list[UserProfile]:
        docs = self._db.collection(self.USERS).limit(limit * 3).stream()
        users = []
        for doc in docs:
            data = doc.to_dict() or {}
            data["uid"] = doc.id
            users.append(UserProfile.from_dict(data))
        users.sort(key=lambda u: u.created_at, reverse=True)
        return users[:limit]

    def record_audit(self, event: AuditEvent) -> AuditEvent:
        self._db.collection(self.AUDIT).document(event.id).set(event.to_dict())
        return event

    def list_audit_events(
        self,
        *,
        user_id: str | None = None,
        event_type: str | None = None,
        limit: int = 100,
    ) -> list[AuditEvent]:
        query = self._db.collection(self.AUDIT)
        if user_id:
            query = query.where("user_id", "==", user_id)
        elif event_type:
            query = query.where("event_type", "==", event_type)
        docs = query.limit(max(limit * 3, 100)).stream()
        events = [_audit_from_doc(doc.id, doc.to_dict() or {}) for doc in docs]
        if user_id and event_type:
            events = [e for e in events if e.event_type == event_type]
        events.sort(key=lambda e: e.created_at, reverse=True)
        return events[:limit]

    def record_usage(self, record: UsageRecord) -> UsageRecord:
        self._db.collection(self.USAGE).document(record.id).set(record.to_dict())
        return record

    def list_usage_records(
        self,
        *,
        user_id: str | None = None,
        workflow: str | None = None,
        limit: int = 200,
    ) -> list[UsageRecord]:
        query = self._db.collection(self.USAGE)
        if user_id:
            query = query.where("user_id", "==", user_id)
        elif workflow:
            query = query.where("workflow", "==", workflow)
        docs = query.limit(max(limit * 3, 100)).stream()
        records = [_usage_from_doc(doc.id, doc.to_dict() or {}) for doc in docs]
        if user_id and workflow:
            records = [r for r in records if r.workflow == workflow]
        records.sort(key=lambda r: r.created_at, reverse=True)
        return records[:limit]

    def create_feedback(self, item: FeedbackItem) -> FeedbackItem:
        self._db.collection(self.FEEDBACK).document(item.id).set(item.to_dict())
        return item

    def list_feedback(
        self,
        *,
        user_id: str | None = None,
        status: str | None = None,
        limit: int = 100,
    ) -> list[FeedbackItem]:
        query = self._db.collection(self.FEEDBACK)
        if user_id:
            query = query.where("user_id", "==", user_id)
        elif status:
            query = query.where("status", "==", status)
        docs = query.limit(max(limit * 3, 100)).stream()
        items = [_feedback_from_doc(doc.id, doc.to_dict() or {}) for doc in docs]
        if user_id and status:
            items = [f for f in items if f.status == status]
        items.sort(key=lambda f: f.created_at, reverse=True)
        return items[:limit]

    def update_feedback(self, feedback_id: str, **fields: Any) -> FeedbackItem | None:
        ref = self._db.collection(self.FEEDBACK).document(feedback_id)
        doc = ref.get()
        if not doc.exists:
            return None
        updates = {k: v for k, v in fields.items() if v is not None}
        updates["updated_at"] = utc_now().isoformat()
        ref.update(updates)
        merged = doc.to_dict() or {}
        merged.update(updates)
        return _feedback_from_doc(feedback_id, merged)

    def count_recent_feedback(self, user_id: str, hours: int = FEEDBACK_RATE_WINDOW_HOURS) -> int:
        cutoff = utc_now() - timedelta(hours=hours)
        docs = self._db.collection(self.FEEDBACK).where("user_id", "==", user_id).stream()
        count = 0
        for doc in docs:
            data = doc.to_dict() or {}
            created = data.get("created_at")
            if isinstance(created, str) and datetime.fromisoformat(created) >= cutoff:
                count += 1
        return count

    def dashboard_stats(self) -> dict[str, Any]:
        memory = MemoryStore()
        for doc in self._db.collection(self.USERS).stream():
            data = doc.to_dict() or {}
            data["uid"] = doc.id
            memory.upsert_user(UserProfile.from_dict(data))
        for doc in self._db.collection(self.AUDIT).stream():
            memory.record_audit(_audit_from_doc(doc.id, doc.to_dict() or {}))
        for doc in self._db.collection(self.USAGE).stream():
            memory.record_usage(_usage_from_doc(doc.id, doc.to_dict() or {}))
        return memory.dashboard_stats()


def _audit_from_doc(doc_id: str, data: dict[str, Any]) -> AuditEvent:
    created = data.get("created_at")
    return AuditEvent(
        id=doc_id,
        user_id=data.get("user_id"),
        event_type=data.get("event_type", ""),
        workflow=data.get("workflow"),
        session_id=data.get("session_id"),
        metadata=data.get("metadata") or {},
        ip_hash=data.get("ip_hash"),
        created_at=datetime.fromisoformat(created) if isinstance(created, str) else utc_now(),
    )


def _usage_from_doc(doc_id: str, data: dict[str, Any]) -> UsageRecord:
    created = data.get("created_at")
    return UsageRecord(
        id=doc_id,
        user_id=data.get("user_id", ""),
        session_id=data.get("session_id"),
        workflow=data.get("workflow", ""),
        operation=data.get("operation", ""),
        quantity=int(data.get("quantity", 0)),
        estimated_cost_usd=float(data.get("estimated_cost_usd", 0)),
        credits_charged=int(data.get("credits_charged", 0)),
        created_at=datetime.fromisoformat(created) if isinstance(created, str) else utc_now(),
    )


def _feedback_from_doc(doc_id: str, data: dict[str, Any]) -> FeedbackItem:
    created = data.get("created_at")
    updated = data.get("updated_at")
    return FeedbackItem(
        id=doc_id,
        user_id=data.get("user_id"),
        email=data.get("email"),
        category=data.get("category", "other"),
        title=data.get("title", ""),
        body=data.get("body", ""),
        status=data.get("status", "open"),
        admin_note=data.get("admin_note"),
        created_at=datetime.fromisoformat(created) if isinstance(created, str) else utc_now(),
        updated_at=datetime.fromisoformat(updated) if isinstance(updated, str) else utc_now(),
    )


def hash_ip(ip: str | None) -> str | None:
    if not ip:
        return None
    return hashlib.sha256(ip.encode()).hexdigest()[:16]


_store: DataStore | None = None


def get_store() -> DataStore:
    global _store
    if _store is None:
        if os.getenv("AUTH_DISABLED", "").lower() in ("1", "true", "yes"):
            _store = MemoryStore()
        else:
            _store = FirestoreStore()
    return _store


def new_audit_event(
    *,
    user_id: str | None,
    event_type: str,
    workflow: str | None = None,
    session_id: str | None = None,
    metadata: dict[str, Any] | None = None,
    ip_hash: str | None = None,
) -> AuditEvent:
    return AuditEvent(
        id=str(uuid.uuid4()),
        user_id=user_id,
        event_type=event_type,
        workflow=workflow,
        session_id=session_id,
        metadata=metadata or {},
        ip_hash=ip_hash,
    )


def new_usage_record(
    *,
    user_id: str,
    workflow: str,
    operation: str,
    quantity: int,
    estimated_cost_usd: float,
    session_id: str | None = None,
) -> UsageRecord:
    return UsageRecord(
        id=str(uuid.uuid4()),
        user_id=user_id,
        workflow=workflow,
        operation=operation,
        quantity=quantity,
        estimated_cost_usd=estimated_cost_usd,
        session_id=session_id,
    )
