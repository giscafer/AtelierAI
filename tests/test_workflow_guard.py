"""Tests for workflow duplicate-run guard."""

import pytest
from fastapi.testclient import TestClient

from ai_fashion_house.web.api import api
from ai_fashion_house.web.auth import DEV_USER_ID
from ai_fashion_house.web.workflow_guard import (
    WorkflowInProgressError,
    release_try_on_session,
    release_user_workflow,
    reset_workflow_guard_for_tests,
    try_acquire_try_on_session,
    try_acquire_user_workflow,
)

client = TestClient(api)

TRY_ON_BODY = {
    "session_id": "test-session-guard-001",
    "model_image": {"data": "aGVsbG8=", "mime_type": "image/png"},
    "fabric_image": {"data": "aGVsbG8=", "mime_type": "image/png"},
    "from_fabric": False,
    "garment_description": "short sleeve T-shirt",
    "category": "upper_body",
}


@pytest.fixture(autouse=True)
def disable_credits_and_reset_guard(monkeypatch):
    monkeypatch.setenv("CREDITS_ENABLED", "0")
    import ai_fashion_house.db.store as store_mod

    store_mod._store = None
    reset_workflow_guard_for_tests()
    yield
    reset_workflow_guard_for_tests()


def test_user_workflow_slot_blocks_duplicate():
    try_acquire_user_workflow("user-a", "fabric_weaver", "try_on")
    with pytest.raises(WorkflowInProgressError):
        try_acquire_user_workflow("user-a", "fabric_weaver", "try_on")
    release_user_workflow("user-a", "fabric_weaver", "try_on")


def test_try_on_session_slot_blocks_duplicate():
    try_acquire_try_on_session("session-a", "job-1")
    with pytest.raises(WorkflowInProgressError) as exc:
        try_acquire_try_on_session("session-a", "job-2")
    assert "会话" in exc.value.message
    release_try_on_session("session-a", "job-1")


def test_fabric_weaver_try_on_api_returns_409_when_user_slot_held(monkeypatch):
    async def noop_run(_job, _data):
        return None

    monkeypatch.setattr(
        "ai_fashion_house.web.api.run_fabric_weaver_try_on",
        noop_run,
    )
    try_acquire_user_workflow(DEV_USER_ID, "fabric_weaver", "try_on")

    response = client.post("/workflows/fabric-weaver/try-on", json=TRY_ON_BODY)
    assert response.status_code == 409
    assert "进行中" in response.json()["detail"]
