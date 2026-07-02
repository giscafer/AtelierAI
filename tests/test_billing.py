"""Billing / credits API tests."""

import pytest
from fastapi.testclient import TestClient

from ai_fashion_house.web.api import api

client = TestClient(api)


def _set_dev_user_role(role: str) -> None:
    from ai_fashion_house.db.models import UserProfile, utc_now
    from ai_fashion_house.db.store import get_store
    from ai_fashion_house.web.auth import DEV_USER_ID

    store = get_store()
    existing = store.get_user(DEV_USER_ID)
    store.upsert_user(
        UserProfile(
            uid=DEV_USER_ID,
            email=existing.email if existing else "dev@local.atelier",
            display_name=existing.display_name if existing else "Dev User",
            role=role,
            created_at=existing.created_at if existing else utc_now(),
        )
    )


@pytest.fixture(autouse=True)
def enable_credits(monkeypatch):
    monkeypatch.setenv("CREDITS_ENABLED", "1")
    import ai_fashion_house.db.store as store_mod

    store_mod._store = None


def test_billing_status_disabled(monkeypatch):
    monkeypatch.setenv("CREDITS_ENABLED", "0")
    import ai_fashion_house.db.store as store_mod

    store_mod._store = None
    response = client.get("/billing/status")
    assert response.status_code == 200
    assert response.json()["enabled"] is False
    assert response.json()["signup_credits"] == 0


def test_billing_status_includes_signup_credits():
    response = client.get("/billing/status")
    assert response.status_code == 200
    body = response.json()
    assert body["enabled"] is True
    assert body["signup_credits"] == 50


def test_billing_status_enabled():
    response = client.get("/billing/status")
    assert response.status_code == 200
    assert response.json()["enabled"] is True


def test_billing_me_disabled(monkeypatch):
    monkeypatch.setenv("CREDITS_ENABLED", "0")
    import ai_fashion_house.db.store as store_mod

    store_mod._store = None
    response = client.get("/billing/me")
    assert response.status_code == 200
    assert response.json()["enabled"] is False


def test_billing_me_initializes_free_plan():
    _set_dev_user_role("user")
    response = client.get("/billing/me")
    assert response.status_code == 200
    body = response.json()
    assert body["enabled"] is True
    assert body["plan"]["plan_id"] == "free"
    assert body.get("staff_plan_override") is False
    assert body["balance"] == 50
    assert len(body["recent_transactions"]) >= 1
    assert body["recent_transactions"][0]["reason"] == "signup_grant"


def test_staff_user_gets_enterprise_plan():
    _set_dev_user_role("admin")
    response = client.get("/billing/me")
    assert response.status_code == 200
    body = response.json()
    assert body["plan"]["plan_id"] == "enterprise"
    assert body["plan"]["video_allowed"] is True
    assert body.get("staff_plan_override") is True
    # 库内 subscription 仍为 free，仅展示/权益覆盖
    assert body["subscription"]["plan_id"] == "free"


def test_billing_plans_list():
    response = client.get("/billing/plans")
    assert response.status_code == 200
    body = response.json()
    assert body["enabled"] is True
    plan_ids = {p["plan_id"] for p in body["plans"]}
    assert {"free", "studio", "team", "enterprise"}.issubset(plan_ids)


def test_admin_adjust_credits():
    from ai_fashion_house.db.models import UserProfile, utc_now
    from ai_fashion_house.db.store import get_store

    store = get_store()
    store.upsert_user(
        UserProfile(
            uid="billing-target-1",
            email="billing@test.local",
            display_name="Billing Target",
            role="user",
            created_at=utc_now(),
        )
    )

    response = client.patch(
        "/admin/users/billing-target-1/billing/credits",
        json={"delta": 100, "note": "Test grant"},
    )
    assert response.status_code == 200
    assert response.json()["balance"] == 150  # 50 signup + 100 admin

    detail = client.get("/admin/users/billing-target-1")
    assert detail.status_code == 200
    assert detail.json()["billing"]["balance"] == 150


def test_admin_change_plan_requires_super_admin():
    from ai_fashion_house.db.models import UserProfile, utc_now
    from ai_fashion_house.db.store import get_store
    from ai_fashion_house.web.auth import DEV_USER_ID

    store = get_store()
    store.upsert_user(
        UserProfile(
            uid=DEV_USER_ID,
            email="dev@local.atelier",
            display_name="Dev User",
            role="admin",
            created_at=utc_now(),
        )
    )
    store.upsert_user(
        UserProfile(
            uid="billing-target-2",
            email="billing2@test.local",
            display_name="Billing Target 2",
            role="user",
            created_at=utc_now(),
        )
    )

    response = client.patch(
        "/admin/users/billing-target-2/billing/plan",
        json={"plan_id": "studio"},
    )
    assert response.status_code == 403


def test_super_admin_can_change_plan():
    from ai_fashion_house.db.models import UserProfile, utc_now
    from ai_fashion_house.db.store import get_store
    from ai_fashion_house.web.auth import DEV_USER_ID

    store = get_store()
    store.upsert_user(
        UserProfile(
            uid=DEV_USER_ID,
            email="dev@local.atelier",
            display_name="Dev User",
            role="super_admin",
            created_at=utc_now(),
        )
    )
    store.upsert_user(
        UserProfile(
            uid="billing-target-3",
            email="billing3@test.local",
            display_name="Billing Target 3",
            role="user",
            created_at=utc_now(),
        )
    )

    response = client.patch(
        "/admin/users/billing-target-3/billing/plan",
        json={"plan_id": "studio"},
    )
    assert response.status_code == 200
    assert response.json()["plan_id"] == "studio"

    detail = client.get("/admin/users/billing-target-3")
    assert detail.json()["billing"]["plan"]["plan_id"] == "studio"


def test_admin_billing_disabled_returns_404(monkeypatch):
    monkeypatch.setenv("CREDITS_ENABLED", "0")
    import ai_fashion_house.db.store as store_mod

    store_mod._store = None
    response = client.patch(
        "/admin/users/any-user/billing/credits",
        json={"delta": 10},
    )
    assert response.status_code == 404


def test_video_workflow_rejected_on_free_plan():
    _set_dev_user_role("user")
    response = client.post(
        "/workflows/library/video",
        json={"item_id": "library/test.jpg", "scene_description": "Runway walk"},
    )
    assert response.status_code == 403
    assert "视频" in response.json()["detail"]

    response = client.post(
        "/workflows/fabric-weaver/video",
        json={"session_id": "sess-1", "selected_image": 1, "scene_description": "Runway walk"},
    )
    assert response.status_code == 403


def test_video_workflow_allowed_when_billing_disabled(monkeypatch):
    monkeypatch.setenv("CREDITS_ENABLED", "0")
    import ai_fashion_house.db.store as store_mod

    store_mod._store = None
    response = client.post(
        "/workflows/fabric-weaver/video",
        json={"session_id": "sess-1", "selected_image": 1, "scene_description": "Runway walk"},
    )
    assert response.status_code == 202


def test_workflow_rejected_when_insufficient_credits():
    _set_dev_user_role("user")
    from ai_fashion_house.db.models import CreditBalance
    from ai_fashion_house.db.store import get_store
    from ai_fashion_house.web.auth import DEV_USER_ID

    store = get_store()
    store.set_credit_balance(CreditBalance(user_id=DEV_USER_ID, balance=5))

    response = client.post(
        "/workflows/start-design",
        json={"prompt": "test silk evening gown"},
    )
    assert response.status_code == 402
    assert "积分不足" in response.json()["detail"]


def test_workflow_charges_credits_on_start():
    _set_dev_user_role("user")
    from ai_fashion_house.db.models import CreditBalance
    from ai_fashion_house.db.store import get_store
    from ai_fashion_house.web.auth import DEV_USER_ID

    store = get_store()
    store.set_credit_balance(CreditBalance(user_id=DEV_USER_ID, balance=100))

    response = client.post(
        "/workflows/start-design",
        json={"prompt": "test silk evening gown"},
    )
    assert response.status_code == 202
    after = client.get("/billing/me").json()["balance"]
    assert after == 65


def test_video_credit_estimates_are_consistent():
    from ai_fashion_house.services.billing import estimate_workflow_credits, get_workflow_credit_estimates

    video_credits = get_workflow_credit_estimates()["library_video"]
    library = estimate_workflow_credits(workflow="library_video", phase="video")
    weaver = estimate_workflow_credits(workflow="fabric_weaver", phase="video")
    assert library == weaver == video_credits


def test_try_on_credit_estimates_by_mode():
    from ai_fashion_house.services.billing import estimate_workflow_credits, get_workflow_credit_estimates

    estimates = get_workflow_credit_estimates()
    assert estimates["fabric_weaver:try_on"] == 35
    assert estimates["fabric_weaver:try_on_from_fabric"] == 50
    assert estimate_workflow_credits(workflow="fabric_weaver", phase="try_on") == 35
    assert estimate_workflow_credits(
        workflow="fabric_weaver",
        phase="try_on",
        try_on_from_fabric=True,
    ) == 50
    assert estimate_workflow_credits(
        workflow="fabric_weaver",
        phase="try_on",
        try_on_from_fabric=False,
    ) == 35


def test_workflow_credits_env_override(monkeypatch):
    monkeypatch.setenv("BILLING_CREDITS_START_DESIGN", "40")
    monkeypatch.setenv("BILLING_CREDITS_VIDEO", "500")
    from ai_fashion_house.services.billing import estimate_workflow_credits, get_workflow_credit_estimates

    estimates = get_workflow_credit_estimates()
    assert estimates["start_design"] == 40
    assert estimates["library_video"] == 500
    assert estimate_workflow_credits(workflow="start_design") == 40
    assert estimate_workflow_credits(workflow="library_video", phase="video") == 500


def test_signup_credits_env(monkeypatch):
    monkeypatch.setenv("BILLING_SIGNUP_CREDITS", "80")
    import ai_fashion_house.db.store as store_mod

    store_mod._store = None
    from ai_fashion_house.db.models import UserProfile, utc_now
    from ai_fashion_house.db.store import get_store

    store = get_store()
    store.upsert_user(
        UserProfile(
            uid="signup-credits-user",
            email="signup@test.local",
            display_name="Signup Test",
            role="user",
            created_at=utc_now(),
        )
    )
    response = client.get("/billing/me")
    # dev user gets initialized first in autouse - test signup via ensure on new user
    from ai_fashion_house.services.billing import ensure_user_billing, get_credit_balance

    ensure_user_billing("signup-credits-user")
    assert get_credit_balance("signup-credits-user") == 80


def test_monthly_grant_free_plan_advances_period_only():
    """Free users get signup credits only — no subscription_grant on period rollover."""
    from datetime import timedelta

    import ai_fashion_house.db.store as store_mod

    store_mod._store = None
    from ai_fashion_house.db.models import CreditBalance, Subscription, UserProfile, utc_now
    from ai_fashion_house.db.store import get_store

    store = get_store()
    store.upsert_user(
        UserProfile(
            uid="test-monthly-free-user",
            email="monthly-free@test.local",
            display_name="Monthly Free",
            role="user",
            created_at=utc_now(),
        )
    )
    expired_end = utc_now() - timedelta(days=1)
    expired_start = expired_end.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    store.upsert_subscription(
        Subscription(
            user_id="test-monthly-free-user",
            plan_id="free",
            status="active",
            current_period_start=expired_start,
            current_period_end=expired_end,
        )
    )
    store.set_credit_balance(CreditBalance(user_id="test-monthly-free-user", balance=100))

    from ai_fashion_house.services.billing import ensure_monthly_grant, get_credit_balance

    assert ensure_monthly_grant("test-monthly-free-user") is False
    assert get_credit_balance("test-monthly-free-user") == 100
    txs = store.list_credit_transactions(user_id="test-monthly-free-user", limit=20)
    assert not any(t.reason == "subscription_grant" for t in txs)


def test_monthly_grant_paid_plan_on_renewal():
    """Paid plans receive subscription credits when the billing period rolls over."""
    from datetime import timedelta

    import ai_fashion_house.db.store as store_mod

    store_mod._store = None
    from ai_fashion_house.db.models import CreditBalance, Subscription, UserProfile, utc_now
    from ai_fashion_house.db.store import get_store

    store = get_store()
    store.upsert_user(
        UserProfile(
            uid="test-monthly-user",
            email="monthly@test.local",
            display_name="Monthly Test",
            role="user",
            created_at=utc_now(),
        )
    )
    expired_end = utc_now() - timedelta(days=1)
    expired_start = expired_end.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    store.upsert_subscription(
        Subscription(
            user_id="test-monthly-user",
            plan_id="studio",
            status="active",
            current_period_start=expired_start,
            current_period_end=expired_end,
        )
    )
    store.set_credit_balance(CreditBalance(user_id="test-monthly-user", balance=100))

    from ai_fashion_house.services.billing import ensure_monthly_grant, get_credit_balance

    assert ensure_monthly_grant("test-monthly-user") is True
    assert get_credit_balance("test-monthly-user") == 600
    txs = store.list_credit_transactions(user_id="test-monthly-user", limit=20)
    assert any(t.reason == "subscription_grant" and t.delta == 500 for t in txs)


def test_plans_include_subscription_credits():
    response = client.get("/billing/plans")
    assert response.status_code == 200
    plans = {p["plan_id"]: p for p in response.json()["plans"]}
    assert plans["free"]["monthly_credits"] == 0
    assert plans["studio"]["monthly_credits"] == 500
    assert plans["team"]["monthly_credits"] == 2000


def test_super_admin_change_plan_grants_subscription_credits():
    from ai_fashion_house.db.models import UserProfile, utc_now
    from ai_fashion_house.db.store import get_store
    from ai_fashion_house.web.auth import DEV_USER_ID

    store = get_store()
    store.upsert_user(
        UserProfile(
            uid=DEV_USER_ID,
            email="dev@local.atelier",
            display_name="Dev User",
            role="super_admin",
            created_at=utc_now(),
        )
    )
    store.upsert_user(
        UserProfile(
            uid="billing-target-4",
            email="billing4@test.local",
            display_name="Billing Target 4",
            role="user",
            created_at=utc_now(),
        )
    )

    response = client.patch(
        "/admin/users/billing-target-4/billing/plan",
        json={"plan_id": "studio"},
    )
    assert response.status_code == 200

    detail = client.get("/admin/users/billing-target-4")
    assert detail.json()["billing"]["balance"] == 550  # 50 signup + 500 studio
    txs = store.list_credit_transactions(user_id="billing-target-4", limit=20)
    assert any(t.reason == "subscription_grant" and t.delta == 500 for t in txs)


def test_billing_status_includes_contact_email():
    response = client.get("/billing/status")
    assert response.status_code == 200
    body = response.json()
    assert body["enabled"] is True
    assert "@" in body["contact_email"]


def test_credit_activity_includes_workflow_key():
    _set_dev_user_role("user")
    from ai_fashion_house.db.models import CreditBalance
    from ai_fashion_house.db.store import get_store
    from ai_fashion_house.services.billing import build_credit_activity, charge_workflow_credits
    from ai_fashion_house.web.auth import DEV_USER_ID

    store = get_store()
    store.set_credit_balance(CreditBalance(user_id=DEV_USER_ID, balance=200))
    charge_workflow_credits(
        DEV_USER_ID,
        workflow="start_design",
        phase=None,
        job_id="activity-test-job",
    )

    response = client.get("/billing/me")
    activity = response.json()["credit_activity"]
    assert len(activity) >= 1
    charge = next(item for item in activity if item["reason"] == "usage_charge")
    assert charge["delta"] == -35
    assert charge["label_key"] == "start_design"
    assert charge["created_at"]

    txs = store.list_credit_transactions(user_id=DEV_USER_ID, limit=5)
    built = build_credit_activity(txs)
    assert any(item["workflow_key"] == "start_design" for item in built)


def test_staff_user_workflow_skips_credit_charge():
    _set_dev_user_role("super_admin")
    from ai_fashion_house.db.models import CreditBalance
    from ai_fashion_house.db.store import get_store
    from ai_fashion_house.web.auth import DEV_USER_ID

    store = get_store()
    store.set_credit_balance(CreditBalance(user_id=DEV_USER_ID, balance=5))

    before = client.get("/billing/me").json()["balance"]
    response = client.post(
        "/workflows/start-design",
        json={"prompt": "test silk evening gown"},
    )
    assert response.status_code == 202
    after = client.get("/billing/me").json()["balance"]
    assert after == before
