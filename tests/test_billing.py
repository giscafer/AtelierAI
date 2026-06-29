"""Billing / credits API tests."""

import pytest
from fastapi.testclient import TestClient

from ai_fashion_house.web.api import api

client = TestClient(api)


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
    response = client.get("/billing/me")
    assert response.status_code == 200
    body = response.json()
    assert body["enabled"] is True
    assert body["plan"]["plan_id"] == "free"
    assert body["balance"] == 50
    assert len(body["recent_transactions"]) >= 1
    assert body["recent_transactions"][0]["reason"] == "signup_grant"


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
