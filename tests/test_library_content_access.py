"""Library content proxy access token tests."""

from urllib.parse import parse_qs, urlparse

from ai_fashion_house.utils.library import (
    _library_item_proxy_url,
    sign_library_content_access,
    verify_library_content_access,
)

BLOB = "library/users/test-user/images/2026/06/29/sample.png"


def test_sign_and_verify_access_token():
    token = sign_library_content_access(BLOB)
    assert verify_library_content_access(BLOB, token)


def test_access_token_rejects_wrong_blob():
    token = sign_library_content_access(BLOB)
    assert not verify_library_content_access("library/users/other/images/x.png", token)


def test_access_token_rejects_malformed():
    assert not verify_library_content_access(BLOB, "not-a-token")


def test_proxy_url_includes_access_query():
    url = _library_item_proxy_url(BLOB)
    assert "/content?access=" in url
    query = parse_qs(urlparse(url).query)
    assert verify_library_content_access(BLOB, query["access"][0])


def test_force_api_proxy(monkeypatch):
    from unittest.mock import MagicMock, patch

    from ai_fashion_house.utils import library as lib

    monkeypatch.setenv("LIBRARY_USE_API_PROXY", "1")
    blob = MagicMock()
    blob.name = BLOB

    with patch.object(lib, "generate_blob_get_signed_url") as mock_sign:
        url = lib._item_access_url(blob)

    mock_sign.assert_not_called()
    assert url.startswith("/api/library/items/")
    assert "access=" in url
