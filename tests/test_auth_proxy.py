"""Auth proxy mode tests (Firebase REST mocked)."""

from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from ai_fashion_house.web.api import api

client = TestClient(api)

MOCK_TOKENS = {
    "idToken": "fake-id-token",
    "refreshToken": "fake-refresh-token",
    "expiresIn": "3600",
    "localId": "firebase-uid-1",
}

MOCK_DECODED = {
    "uid": "firebase-uid-1",
    "email": "user@example.com",
    "name": "Test User",
}


@pytest.fixture
def proxy_mode(monkeypatch):
    monkeypatch.setenv("AUTH_CLIENT_MODE", "proxy")
    monkeypatch.setenv("FIREBASE_PROJECT_ID", "test-project")
    monkeypatch.setenv("FIREBASE_WEB_API_KEY", "test-api-key")
    monkeypatch.setenv("AUTH_DISABLED", "0")


@pytest.fixture
def sdk_mode(monkeypatch):
    monkeypatch.setenv("AUTH_CLIENT_MODE", "sdk")
    monkeypatch.setenv("FIREBASE_PROJECT_ID", "test-project")
    monkeypatch.setenv("AUTH_DISABLED", "0")


def test_auth_config_sdk(sdk_mode):
    response = client.get("/auth/config")
    assert response.status_code == 200
    body = response.json()
    assert body["client_mode"] == "sdk"
    assert body["features"]["google_oauth"] is True
    assert body["features"]["email_password"] is False


def test_auth_config_proxy(proxy_mode):
    response = client.get("/auth/config")
    assert response.status_code == 200
    body = response.json()
    assert body["client_mode"] == "proxy"
    assert body["features"]["email_password"] is True
    assert body["features"]["google_oauth"] is False


def test_proxy_login_sets_cookies(proxy_mode):
    with (
        patch(
            "ai_fashion_house.web.auth_routes.sign_in_with_password",
            new_callable=AsyncMock,
            return_value=MOCK_TOKENS,
        ),
        patch(
            "ai_fashion_house.web.auth_routes.verify_id_token",
            return_value=MOCK_DECODED,
        ),
        patch(
            "ai_fashion_house.web.auth_routes.sync_user_from_token",
        ) as mock_sync,
    ):
        from ai_fashion_house.web.auth import AuthUser

        mock_sync.return_value = AuthUser(
            uid="firebase-uid-1",
            email="user@example.com",
            display_name="Test User",
            role="user",
            status="active",
        )
        response = client.post(
            "/auth/login",
            json={"email": "user@example.com", "password": "secret12"},
        )

    assert response.status_code == 200
    assert response.json()["uid"] == "firebase-uid-1"
    assert "atelier_id_token" in response.cookies
    assert "atelier_refresh" in response.cookies


def test_proxy_register(proxy_mode):
    with (
        patch(
            "ai_fashion_house.web.auth_routes.sign_up_with_password",
            new_callable=AsyncMock,
            return_value=MOCK_TOKENS,
        ),
        patch(
            "ai_fashion_house.web.auth_routes.verify_id_token",
            return_value=MOCK_DECODED,
        ),
        patch(
            "ai_fashion_house.web.auth_routes.sync_user_from_token",
        ) as mock_sync,
    ):
        from ai_fashion_house.web.auth import AuthUser

        mock_sync.return_value = AuthUser(
            uid="firebase-uid-1",
            email="new@example.com",
            display_name="new",
            role="user",
            status="active",
        )
        response = client.post(
            "/auth/register",
            json={"email": "new@example.com", "password": "secret12"},
        )

    assert response.status_code == 201


def test_proxy_endpoints_404_in_sdk_mode(sdk_mode):
    response = client.post(
        "/auth/login",
        json={"email": "a@b.com", "password": "secret12"},
    )
    assert response.status_code == 404


def test_me_with_id_token_cookie(proxy_mode):
    with (
        patch(
            "ai_fashion_house.web.auth.verify_id_token",
            return_value=MOCK_DECODED,
        ),
        patch(
            "ai_fashion_house.web.auth.sync_user_from_token",
        ) as mock_sync,
    ):
        from ai_fashion_house.web.auth import AuthUser

        mock_sync.return_value = AuthUser(
            uid="firebase-uid-1",
            email="user@example.com",
            display_name="Test User",
            role="user",
            status="active",
        )
        client.cookies.set("atelier_id_token", "fake-id-token")
        response = client.get("/auth/me")

    assert response.status_code == 200
    assert response.json()["email"] == "user@example.com"


def test_password_reset_returns_204(proxy_mode):
    with patch(
        "ai_fashion_house.web.auth_routes.send_password_reset_email",
        new_callable=AsyncMock,
    ) as mock_send:
        response = client.post(
            "/auth/password-reset",
            json={"email": "user@example.com"},
        )

    assert response.status_code == 204
    mock_send.assert_awaited_once_with("user@example.com")


def test_logout_returns_204(proxy_mode):
    response = client.post("/auth/logout")
    assert response.status_code == 204


def test_firebase_rest_error_mapping():
    from ai_fashion_house.web.firebase_rest import _parse_error_response

    err = _parse_error_response({"error": {"message": "EMAIL_EXISTS", "code": 400}})
    assert "已注册" in str(err)
    assert err.status_code == 400
