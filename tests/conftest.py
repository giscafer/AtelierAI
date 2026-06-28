"""Pytest configuration — auth disabled with in-memory Firestore."""

import os

import pytest

from ai_fashion_house.db.models import UserProfile, utc_now
from ai_fashion_house.db.store import get_store
from ai_fashion_house.web.auth import DEV_USER_ID

os.environ.setdefault("AUTH_DISABLED", "1")


@pytest.fixture(autouse=True)
def _reset_dev_admin_user():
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
    yield
