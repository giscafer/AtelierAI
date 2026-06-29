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


def test_admin_suspend_user():
    from ai_fashion_house.db.models import UserProfile, utc_now
    from ai_fashion_house.db.store import get_store

    store = get_store()
    store.upsert_user(
        UserProfile(
            uid="target-user-1",
            email="target@test.local",
            display_name="Target",
            role="user",
            status="active",
            created_at=utc_now(),
        )
    )

    response = client.patch("/admin/users/target-user-1", json={"status": "suspended"})
    assert response.status_code == 200
    assert response.json()["status"] == "suspended"

    response = client.patch("/admin/users/target-user-1", json={"status": "active"})
    assert response.status_code == 200
    assert response.json()["status"] == "active"


def test_admin_cannot_suspend_self():
    from ai_fashion_house.web.auth import DEV_USER_ID

    response = client.patch(f"/admin/users/{DEV_USER_ID}", json={"status": "suspended"})
    assert response.status_code == 403


def test_admin_role_change_requires_super_admin():
    from ai_fashion_house.db.models import UserProfile, utc_now
    from ai_fashion_house.db.store import get_store

    store = get_store()
    store.upsert_user(
        UserProfile(
            uid="target-user-2",
            email="target2@test.local",
            display_name="Target 2",
            role="user",
            created_at=utc_now(),
        )
    )

    response = client.patch("/admin/users/target-user-2", json={"role": "admin"})
    assert response.status_code == 403


def test_super_admin_can_change_role():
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
            uid="target-user-3",
            email="target3@test.local",
            display_name="Target 3",
            role="user",
            created_at=utc_now(),
        )
    )

    response = client.patch("/admin/users/target-user-3", json={"role": "admin"})
    assert response.status_code == 200
    assert response.json()["role"] == "admin"


def test_admin_list_users_pagination_and_filters():
    from ai_fashion_house.db.models import UserProfile, utc_now
    from ai_fashion_house.db.store import get_store

    store = get_store()
    for i in range(12):
        store.upsert_user(
            UserProfile(
                uid=f"list-user-{i}",
                email=f"pager{i}@users-pagination.test",
                display_name=f"User {i}",
                role="user",
                status="suspended" if i % 4 == 0 else "active",
                created_at=utc_now(),
            )
        )

    response = client.get("/admin/users?page=1&limit=10&email=users-pagination.test")
    assert response.status_code == 200
    body = response.json()
    assert len(body["users"]) == 10
    assert body["total"] == 12
    assert body["pages"] == 2

    response = client.get("/admin/users?email=pager1@&status=active&limit=10")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["users"][0]["email"] == "pager1@users-pagination.test"
    assert body["users"][0]["status"] == "active"

    response = client.get("/admin/users?email=users-pagination.test&status=suspended&limit=10")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 3
    assert all(u["status"] == "suspended" for u in body["users"])


def test_admin_audit_events_pagination_and_filters():
    from ai_fashion_house.db.models import UserProfile, utc_now
    from ai_fashion_house.db.store import get_store, new_audit_event

    store = get_store()
    store.upsert_user(
        UserProfile(
            uid="audit-user-a",
            email="alice@test.local",
            display_name="Alice",
            role="user",
            created_at=utc_now(),
        )
    )
    store.upsert_user(
        UserProfile(
            uid="audit-user-b",
            email="bob@test.local",
            display_name="Bob",
            role="user",
            created_at=utc_now(),
        )
    )

    for i in range(15):
        store.record_audit(
            new_audit_event(
                user_id="audit-user-a" if i % 2 == 0 else "audit-user-b",
                event_type="test.audit.pagination",
                workflow="marketing",
            )
        )

    response = client.get("/admin/audit-events?page=1&limit=10&event_type=test.audit.pagination")
    assert response.status_code == 200
    body = response.json()
    assert len(body["events"]) == 10
    assert body["total"] == 15
    assert body["page"] == 1
    assert body["limit"] == 10
    assert body["pages"] == 2
    assert body["events"][0]["user_email"] in ("alice@test.local", "bob@test.local")

    response = client.get(
        "/admin/audit-events?email=alice&event_type=test.audit.pagination&limit=10"
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 8
    assert all(e["event_type"] == "test.audit.pagination" for e in body["events"])
    assert all("alice" in (e["user_email"] or "") for e in body["events"])

    response = client.get("/admin/audit-events?email=missing-user@test.local")
    assert response.status_code == 200
    assert response.json()["total"] == 0
    assert response.json()["events"] == []
