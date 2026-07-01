"""Library super-admin browse access tests."""

from unittest.mock import patch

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


def test_library_all_users_requires_super_admin():
    _set_dev_user_role("admin")
    response = client.get("/library?all_users=true")
    assert response.status_code == 403

    _set_dev_user_role("user")
    response = client.get("/library?all_users=true")
    assert response.status_code == 403


@patch("ai_fashion_house.web.api.list_library_items")
def test_super_admin_can_list_all_users(mock_list):
    mock_list.return_value = [
        {
            "id": "library/users/u2/images/2026/06/29/a.png",
            "owner_user_id": "u2",
            "workflow": "marketing",
        }
    ]
    _set_dev_user_role("super_admin")
    response = client.get("/library?all_users=true")
    assert response.status_code == 200
    body = response.json()
    assert body["scope"] == "all_users"
    mock_list.assert_called_once()
    assert mock_list.call_args.kwargs["all_users"] is True
    assert mock_list.call_args.kwargs["user_id"] is None


@patch("ai_fashion_house.web.api.list_library_items")
def test_super_admin_can_filter_by_user_id(mock_list):
    mock_list.return_value = []
    _set_dev_user_role("super_admin")
    response = client.get("/library?user_id=other-user")
    assert response.status_code == 200
    assert response.json()["scope"] == "user"
    mock_list.assert_called_once()
    assert mock_list.call_args.kwargs["user_id"] == "other-user"
    assert mock_list.call_args.kwargs["all_users"] is False


@patch("ai_fashion_house.web.api.get_library_item")
def test_super_admin_can_read_other_user_item(mock_get):
    mock_get.return_value = {
        "id": "library/users/u2/images/2026/06/29/a.png",
        "owner_user_id": "u2",
        "workflow": "marketing",
    }
    _set_dev_user_role("super_admin")
    response = client.get("/library/items/library/users/u2/images/2026/06/29/a.png")
    assert response.status_code == 200
    mock_get.assert_called_once()
    assert mock_get.call_args.kwargs["user_id"] is None


def test_regular_user_cannot_filter_other_user_library():
    _set_dev_user_role("user")
    response = client.get("/library?user_id=other-user")
    assert response.status_code == 403
