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
    "email_verified": True,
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


@pytest.fixture
def hybrid_mode(monkeypatch):
    monkeypatch.setenv("AUTH_CLIENT_MODE", "hybrid")
    monkeypatch.setenv("FIREBASE_PROJECT_ID", "test-project")
    monkeypatch.setenv("FIREBASE_WEB_API_KEY", "test-api-key")
    monkeypatch.setenv("AUTH_DISABLED", "0")


def test_auth_config_hybrid(hybrid_mode):
    response = client.get("/auth/config")
    assert response.status_code == 200
    body = response.json()
    assert body["client_mode"] == "hybrid"
    assert body["features"]["email_password"] is True
    assert body["features"]["google_oauth"] is True
    assert body["features"]["magic_link"] is False


def test_hybrid_login_sets_cookies(hybrid_mode):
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
            "ai_fashion_house.web.auth_routes.dispatch_email_verification_email",
            new_callable=AsyncMock,
        ) as mock_send,
    ):
        response = client.post(
            "/auth/register",
            json={"email": "new@example.com", "password": "secret12"},
        )

    assert response.status_code == 201
    body = response.json()
    assert body["verification_sent"] is True
    assert body["email"] == "new@example.com"
    assert "atelier_id_token" not in response.cookies
    mock_send.assert_awaited_once_with("new@example.com")


def test_proxy_login_blocks_unverified_email(proxy_mode):
    with (
        patch(
            "ai_fashion_house.web.auth_routes.sign_in_with_password",
            new_callable=AsyncMock,
            return_value=MOCK_TOKENS,
        ),
        patch(
            "ai_fashion_house.web.auth_routes.verify_id_token",
            return_value={**MOCK_DECODED, "email_verified": False},
        ),
    ):
        response = client.post(
            "/auth/login",
            json={"email": "user@example.com", "password": "secret12"},
        )

    assert response.status_code == 403
    assert "验证邮箱" in response.json()["detail"]


def test_email_verification_confirm(proxy_mode):
    with patch(
        "ai_fashion_house.web.auth_routes.verify_email_oob",
        new_callable=AsyncMock,
        return_value={"email": "user@example.com", "emailVerified": True},
    ) as mock_verify:
        response = client.post(
            "/auth/email-verification/confirm",
            json={"oob_code": "test-oob-code-1234567890"},
        )

    assert response.status_code == 200
    assert response.json()["success"] is True
    mock_verify.assert_awaited_once_with("test-oob-code-1234567890")


def test_email_verification_resend_returns_204(proxy_mode, monkeypatch):
    monkeypatch.setenv("RESEND_API_KEY", "re_test")
    monkeypatch.setenv("AUTH_EMAIL_PROVIDER", "resend")
    monkeypatch.setenv("AUTH_EMAIL_FROM", "Atelier AI <noreply@atelier.leekhub.com>")
    monkeypatch.setenv("APP_PUBLIC_URL", "https://atelier.leekhub.com")

    with patch(
        "ai_fashion_house.web.email_verification.create_email_verification_link",
        new_callable=AsyncMock,
        return_value=(
            "https://proj.firebaseapp.com/__/auth/action"
            "?mode=verifyEmail&oobCode=ABC&apiKey=x"
        ),
    ), patch(
        "ai_fashion_house.web.auth_email._send_resend",
        new_callable=AsyncMock,
    ):
        response = client.post(
            "/auth/email-verification/resend",
            json={"email": "user@example.com"},
        )

    assert response.status_code == 204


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


def test_password_reset_returns_204(proxy_mode, monkeypatch):
    monkeypatch.setenv("RESEND_API_KEY", "re_test")
    monkeypatch.setenv("AUTH_EMAIL_PROVIDER", "resend")
    monkeypatch.setenv("AUTH_EMAIL_FROM", "Atelier AI <noreply@atelier.leekhub.com>")
    monkeypatch.setenv("APP_PUBLIC_URL", "https://atelier.leekhub.com")

    with (
        patch(
            "ai_fashion_house.web.password_reset.create_password_reset_link",
            new_callable=AsyncMock,
            return_value=(
                "https://proj.firebaseapp.com/__/auth/action"
                "?mode=resetPassword&oobCode=ABC&apiKey=x"
            ),
        ),
        patch(
            "ai_fashion_house.web.auth_email._send_resend",
            new_callable=AsyncMock,
        ),
    ):
        response = client.post(
            "/auth/password-reset",
            json={
                "email": "user@example.com",
                "continue_url": "https://atelier.example.com/login",
            },
        )

    assert response.status_code == 204


def test_password_reset_requires_custom_email_when_unconfigured(proxy_mode):
    response = client.post(
        "/auth/password-reset",
        json={"email": "user@example.com"},
    )
    assert response.status_code == 503


def test_password_reset_skips_unknown_email(proxy_mode, monkeypatch):
    from ai_fashion_house.web.firebase_admin_links import PasswordResetSkipped

    monkeypatch.setenv("RESEND_API_KEY", "re_test")
    monkeypatch.setenv("AUTH_EMAIL_PROVIDER", "resend")
    monkeypatch.setenv("AUTH_EMAIL_FROM", "noreply@atelier.leekhub.com")
    monkeypatch.setenv("APP_PUBLIC_URL", "https://atelier.leekhub.com")

    with patch(
        "ai_fashion_house.web.password_reset.create_password_reset_link",
        new_callable=AsyncMock,
        side_effect=PasswordResetSkipped(),
    ):
        response = client.post(
            "/auth/password-reset",
            json={"email": "nobody@example.com"},
        )
    assert response.status_code == 204


def test_generate_reset_link_admin_user_not_found():
    from firebase_admin import auth as firebase_auth

    from ai_fashion_house.web.firebase_admin_links import PasswordResetSkipped, _generate_reset_link_admin

    with (
        patch("ai_fashion_house.web.auth._init_firebase"),
        patch.object(
            firebase_auth,
            "generate_password_reset_link",
            side_effect=firebase_auth.UserNotFoundError("not found"),
        ),
    ):
        try:
            _generate_reset_link_admin("nobody@example.com", continue_url=None)
            assert False, "expected PasswordResetSkipped"
        except PasswordResetSkipped:
            pass


def test_rewrite_password_reset_link():
    from ai_fashion_house.web.firebase_rest import rewrite_password_reset_link

    oob = (
        "https://ai-fashion-500709.firebaseapp.com/__/auth/action"
        "?mode=resetPassword&oobCode=ABC123&apiKey=xyz&lang=en"
    )
    rewritten = rewrite_password_reset_link(oob, "https://atelier.leekhub.com/reset-password")
    assert rewritten.startswith("https://atelier.leekhub.com/reset-password?")
    assert "oobCode=ABC123" in rewritten
    assert "mode=resetPassword" in rewritten


def test_password_reset_email_zh_template():
    from ai_fashion_house.web.auth_email import build_password_reset_email_zh

    content = build_password_reset_email_zh(
        reset_url="https://atelier.leekhub.com/reset-password?oobCode=x",
        to_email="user@example.com",
    )
    assert "重置" in content["subject"]
    assert "重置密码" in content["html"]
    assert "user@example.com" == content["to"]


def test_resend_send_password_reset(monkeypatch):
    from ai_fashion_house.web.auth_email import send_password_reset_email_zh

    monkeypatch.setenv("AUTH_EMAIL_PROVIDER", "resend")
    monkeypatch.setenv("RESEND_API_KEY", "re_test_key")
    monkeypatch.setenv("AUTH_EMAIL_FROM", "Atelier AI <noreply@atelier.leekhub.com>")

    mock_response = AsyncMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {"id": "email-id"}

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock, return_value=mock_response) as mock_post:
        import asyncio

        asyncio.run(
            send_password_reset_email_zh(
                "user@example.com",
                "https://atelier.leekhub.com/reset-password?oobCode=abc",
            )
        )

    assert mock_post.await_count == 1
    payload = mock_post.await_args.kwargs["json"]
    assert payload["from"] == "Atelier AI <noreply@atelier.leekhub.com>"
    assert payload["to"] == ["user@example.com"]
    assert "重置" in payload["subject"]
    assert mock_post.await_args.kwargs["headers"]["Authorization"] == "Bearer re_test_key"


def test_normalize_firebase_locale():
    from ai_fashion_house.web.firebase_rest import locale_from_accept_language, normalize_firebase_locale

    assert normalize_firebase_locale("zh") == "zh-CN"
    assert normalize_firebase_locale("zh-TW") == "zh-TW"
    assert normalize_firebase_locale("en-US") == "en"
    assert locale_from_accept_language("zh-CN,en;q=0.9") == "zh-CN"


def test_send_password_reset_sends_locale_header(monkeypatch):
    from ai_fashion_house.web.firebase_rest import send_password_reset_email

    captured: dict = {}

    async def fake_post_identity(path, payload, *, locale=None):
        captured["path"] = path
        captured["locale"] = locale
        return {}

    monkeypatch.setattr(
        "ai_fashion_house.web.firebase_rest._post_identity",
        fake_post_identity,
    )
    import asyncio

    asyncio.run(send_password_reset_email("user@example.com", locale="zh-CN"))

    assert captured["path"] == "accounts:sendOobCode"
    assert captured["locale"] == "zh-CN"


def test_password_reset_verify_and_confirm(proxy_mode):
    with patch(
        "ai_fashion_house.web.auth_routes.verify_password_reset_oob",
        new_callable=AsyncMock,
        return_value={"email": "user@example.com"},
    ) as mock_verify:
        response = client.get("/auth/password-reset/verify?oob_code=test-oob-code-1234567890")

    assert response.status_code == 200
    body = response.json()
    assert body["email"] == "user@example.com"
    assert "@" in body["email_masked"]
    mock_verify.assert_awaited_once_with("test-oob-code-1234567890")

    with patch(
        "ai_fashion_house.web.auth_routes.complete_password_reset_oob",
        new_callable=AsyncMock,
        return_value={"email": "user@example.com"},
    ) as mock_confirm:
        response = client.post(
            "/auth/password-reset/confirm",
            json={"oob_code": "test-oob-code-1234567890", "password": "newsecret1"},
        )

    assert response.status_code == 200
    assert response.json()["success"] is True
    mock_confirm.assert_awaited_once_with("test-oob-code-1234567890", "newsecret1")


def test_logout_returns_204(proxy_mode):
    response = client.post("/auth/logout")
    assert response.status_code == 204


def test_firebase_rest_error_mapping():
    from ai_fashion_house.web.firebase_rest import _parse_error_response

    err = _parse_error_response({"error": {"message": "EMAIL_EXISTS", "code": 400}})
    assert "已注册" in str(err)
    assert err.status_code == 400
