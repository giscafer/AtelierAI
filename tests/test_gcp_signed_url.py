"""GCS signed URL generation tests."""

from datetime import timedelta
from unittest.mock import MagicMock, patch

import pytest

from ai_fashion_house.utils.gcp_utils import generate_blob_get_signed_url


def test_generate_blob_get_signed_url_direct():
    blob = MagicMock()
    blob.name = "library/users/u1/images/x.png"
    blob.generate_signed_url.return_value = "https://storage.googleapis.com/signed"

    url = generate_blob_get_signed_url(blob, expiration_minutes=30)

    assert url == "https://storage.googleapis.com/signed"
    blob.generate_signed_url.assert_called_once()
    kwargs = blob.generate_signed_url.call_args.kwargs
    assert kwargs["method"] == "GET"
    assert kwargs["expiration"] == timedelta(minutes=30)


def test_generate_blob_get_signed_url_iam_fallback():
    blob = MagicMock()
    blob.name = "library/users/u1/images/x.png"
    blob.generate_signed_url.side_effect = [
        AttributeError("no signer"),
        "https://storage.googleapis.com/iam-signed",
    ]

    creds = MagicMock()
    creds.token = "access-token"
    creds.service_account_email = "runner@project.iam.gserviceaccount.com"

    with patch("google.auth.default", return_value=(creds, "project")):
        url = generate_blob_get_signed_url(blob, expiration_minutes=60)

    assert url == "https://storage.googleapis.com/iam-signed"
    assert blob.generate_signed_url.call_count == 2
    iam_kwargs = blob.generate_signed_url.call_args.kwargs
    assert iam_kwargs["service_account_email"] == "runner@project.iam.gserviceaccount.com"
    assert iam_kwargs["access_token"] == "access-token"


def test_generate_blob_get_signed_url_iam_without_sa_raises():
    blob = MagicMock()
    blob.name = "x.png"
    blob.generate_signed_url.side_effect = AttributeError("no signer")

    creds = MagicMock()
    creds.token = "access-token"
    creds.service_account_email = None

    with (
        patch("google.auth.default", return_value=(creds, "project")),
        patch.dict("os.environ", {"GCS_SIGNING_SERVICE_ACCOUNT": ""}, clear=False),
        pytest.raises(AttributeError),
    ):
        generate_blob_get_signed_url(blob)
