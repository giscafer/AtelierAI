"""Prevent duplicate expensive workflow runs (per user / per try-on session)."""

from __future__ import annotations

import threading

_active_user_slots: dict[str, set[str]] = {}
_user_lock = threading.Lock()

_active_try_on_sessions: dict[str, str] = {}
_session_lock = threading.Lock()


class WorkflowInProgressError(Exception):
    """Raised when a duplicate workflow submission would start a second paid job."""

    def __init__(self, message: str = "已有进行中的任务，请等待完成后再试。") -> None:
        self.message = message
        super().__init__(message)


def _slot_key(workflow: str, phase: str | None) -> str:
    return f"{workflow}:{phase or ''}"


def try_acquire_user_workflow(user_id: str, workflow: str, phase: str | None) -> None:
    key = _slot_key(workflow, phase)
    with _user_lock:
        slots = _active_user_slots.setdefault(user_id, set())
        if key in slots:
            raise WorkflowInProgressError()
        slots.add(key)


def release_user_workflow(user_id: str | None, workflow: str, phase: str | None) -> None:
    if not user_id:
        return
    key = _slot_key(workflow, phase)
    with _user_lock:
        slots = _active_user_slots.get(user_id)
        if not slots:
            return
        slots.discard(key)
        if not slots:
            _active_user_slots.pop(user_id, None)


def try_acquire_try_on_session(session_id: str, job_id: str) -> None:
    with _session_lock:
        existing = _active_try_on_sessions.get(session_id)
        if existing is not None and existing != job_id:
            raise WorkflowInProgressError("该会话已有进行中的换装任务，请勿重复提交。")
        _active_try_on_sessions[session_id] = job_id


def release_try_on_session(session_id: str | None, job_id: str) -> None:
    if not session_id:
        return
    with _session_lock:
        if _active_try_on_sessions.get(session_id) == job_id:
            _active_try_on_sessions.pop(session_id, None)


def reset_workflow_guard_for_tests() -> None:
    """Clear in-memory guard state (unit tests only)."""
    with _user_lock:
        _active_user_slots.clear()
    with _session_lock:
        _active_try_on_sessions.clear()
