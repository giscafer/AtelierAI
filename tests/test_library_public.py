"""Public library browse and publish tests."""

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


@patch("ai_fashion_house.web.api.list_library_items")
def test_any_user_can_list_public_library(mock_list):
    mock_list.return_value = [
        {
            "id": "library/users/admin1/images/2026/07/01/a.png",
            "public": True,
            "owner_user_id": "admin1",
            "workflow": "marketing",
        }
    ]
    _set_dev_user_role("user")
    response = client.get("/library?scope=public")
    assert response.status_code == 200
    body = response.json()
    assert body["scope"] == "public"
    assert body["retention_days"] is None
    assert len(body["items"]) == 1
    mock_list.assert_called_once()
    assert mock_list.call_args.kwargs["public_only"] is True
    assert "days" not in mock_list.call_args.kwargs or mock_list.call_args.kwargs.get("days") is None


def test_listing_cutoff_permanent_for_public_retention():
    from ai_fashion_house.utils.library import PUBLIC_RETENTION_DAYS, _listing_cutoff

    assert PUBLIC_RETENTION_DAYS == 0
    assert _listing_cutoff(PUBLIC_RETENTION_DAYS) is None


def test_regular_user_cannot_publish_library_item():
    _set_dev_user_role("user")
    response = client.patch(
        "/library/items/library/users/u1/images/2026/07/01/a.png",
        json={"public": True},
    )
    assert response.status_code == 403


@patch("ai_fashion_house.web.api.update_library_item")
def test_admin_can_publish_own_library_item(mock_update):
    mock_update.return_value = {
        "id": "library/users/dev-local-user/images/2026/07/01/a.png",
        "public": True,
    }
    _set_dev_user_role("admin")
    response = client.patch(
        "/library/items/library/users/dev-local-user/images/2026/07/01/a.png",
        json={"public": True},
    )
    assert response.status_code == 200
    mock_update.assert_called_once()
    assert mock_update.call_args.kwargs["public"] is True


@patch("ai_fashion_house.web.api.get_library_item")
def test_user_can_read_public_item_metadata(mock_get):
    mock_get.return_value = {
        "id": "library/users/admin1/images/2026/07/01/a.png",
        "public": True,
        "owner_user_id": "admin1",
    }
    _set_dev_user_role("user")
    response = client.get("/library/items/library/users/admin1/images/2026/07/01/a.png")
    assert response.status_code == 200


def test_library_public_flag_in_blob_to_item():
    from ai_fashion_house.utils.library import _blob_to_item

    class FakeBlob:
        name = "library/users/u1/images/2026/07/01/a.png"
        metadata = {"public": "true", "workflow": "marketing"}
        content_type = "image/png"
        time_created = None

    item = _blob_to_item(FakeBlob(), "bucket")
    assert item is not None
    assert item["public"] is True
