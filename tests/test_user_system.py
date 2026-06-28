"""Auth, admin, and feedback API tests (AUTH_DISABLED via conftest)."""

from fastapi.testclient import TestClient

from ai_fashion_house.web.api import api

client = TestClient(api)


def test_auth_me():
    response = client.get("/auth/me")
    assert response.status_code == 200
    body = response.json()
    assert body["uid"]
    assert body["role"] in ("user", "admin", "super_admin")


def test_admin_dashboard():
    response = client.get("/admin/dashboard")
    assert response.status_code == 200
    assert "total_users" in response.json()


def test_admin_forbidden_for_non_admin(monkeypatch):
    from ai_fashion_house.db.models import UserProfile, utc_now
    from ai_fashion_house.db.store import get_store
    from ai_fashion_house.web.auth import DEV_USER_ID

    store = get_store()
    store.upsert_user(
        UserProfile(
            uid=DEV_USER_ID,
            email="user@test.local",
            display_name="Test",
            role="user",
            created_at=utc_now(),
        )
    )
    response = client.get("/admin/dashboard")
    assert response.status_code == 403
    store.upsert_user(
        UserProfile(
            uid=DEV_USER_ID,
            email="dev@local.atelier",
            display_name="Dev User",
            role="admin",
            created_at=utc_now(),
        )
    )


def test_create_feedback():
    response = client.post(
        "/feedback",
        json={"category": "feature", "title": "Dark mode", "body": "Please add dark mode"},
    )
    assert response.status_code == 201
    assert response.json()["status"] == "open"


def test_list_my_feedback():
    response = client.get("/feedback/mine")
    assert response.status_code == 200
    assert "feedback" in response.json()


def test_admin_list_feedback():
    response = client.get("/admin/feedback")
    assert response.status_code == 200
    assert "feedback" in response.json()
