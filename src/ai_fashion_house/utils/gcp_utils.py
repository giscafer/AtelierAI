import io
import logging
import os
import typing
from datetime import timedelta
from urllib.parse import urlparse

import aiohttp
from google.cloud import storage
import mimetypes
from PIL.Image import Image as PIlImage
from PIL import Image

logger = logging.getLogger(__name__)


def parse_gcs_uri(gcs_uri: str) -> tuple[str, str]:
    """
    Parses a GCS URI and returns the bucket name and blob path.

    Args:
        gcs_uri (str): A URI in the format gs://bucket-name or gs://bucket-name/path/to/blob

    Returns:
        tuple[str, str]: Bucket name and blob path (empty string when URI is bucket-only).
    """
    if not gcs_uri.startswith("gs://"):
        raise ValueError("Invalid GCS URI. Must start with 'gs://'")

    parts = gcs_uri[5:].split("/", 1)
    if not parts[0]:
        raise ValueError("GCS URI must include a bucket name.")

    bucket_name = parts[0]
    blob_path = parts[1] if len(parts) == 2 else ""
    return bucket_name, blob_path


def resolve_gcs_output_uri(base_uri: str, relative_path: str) -> str:
    """Build a full gs:// URI from a bucket/prefix URI and a relative object path."""
    bucket_name, prefix = parse_gcs_uri(base_uri)
    blob_path = f"{prefix}/{relative_path}" if prefix else relative_path
    return f"gs://{bucket_name}/{blob_path}"


def generate_blob_get_signed_url(
    blob: storage.Blob,
    *,
    expiration_minutes: int = 60,
) -> str:
    """Generate a V4 signed GET URL; uses IAM signBlob when no local private key is available."""
    import google.auth
    from google.auth.transport.requests import Request as AuthRequest

    expiration = timedelta(minutes=expiration_minutes)
    cdn_host = os.getenv("LIBRARY_SIGNED_URL_HOST", "").strip()
    host_kwargs: dict[str, str] = {}
    if cdn_host:
        host_kwargs["bucket_bound_hostname"] = cdn_host
        host_kwargs["scheme"] = "https"

    try:
        return blob.generate_signed_url(
            version="v4",
            expiration=expiration,
            method="GET",
            **host_kwargs,
        )
    except AttributeError:
        logger.debug("Direct GCS signing unavailable for %s; trying IAM signBlob", blob.name)

    credentials, _ = google.auth.default()
    if credentials.token is None:
        credentials.refresh(AuthRequest())

    sa_email = (
        os.getenv("GCS_SIGNING_SERVICE_ACCOUNT", "").strip()
        or getattr(credentials, "service_account_email", None)
    )
    if not sa_email:
        raise AttributeError("No service account email available for IAM signed URL generation")

    return blob.generate_signed_url(
        version="v4",
        expiration=expiration,
        method="GET",
        service_account_email=sa_email,
        access_token=credentials.token,
        **host_kwargs,
    )


def signed_url_from_gcs_uri(gcs_uri: str, *, expiration_minutes: int = 60) -> str:
    """Return a signed HTTPS GET URL for a GCS object (for external APIs e.g. Replicate)."""
    bucket_name, blob_path = parse_gcs_uri(gcs_uri)
    client = storage.Client()
    blob = client.bucket(bucket_name).blob(blob_path)
    return generate_blob_get_signed_url(blob, expiration_minutes=expiration_minutes)

def download_media_file_from_gcs(bucket_name: str, blob_path: str) -> tuple[bytes, str]:
    """
    Downloads an image or media file from GCS and returns its bytes and MIME type.

    Args:
        bucket_name (str): Name of the GCS bucket.
        blob_path (str): Path to the blob (object) within the bucket.

    Returns:
        tuple[bytes, str]: A tuple containing the media bytes and its MIME type.
    """
    client = storage.Client()
    bucket = client.bucket(bucket_name)
    blob = bucket.blob(blob_path)

    # Download image bytes
    media_bytes = blob.download_as_bytes()

    # Try to detect MIME type from blob name
    mime_type, _ = mimetypes.guess_type(blob_path)
    if mime_type is None:
        # Fallback to GCS metadata (if available)
        blob.reload()
        mime_type = blob.content_type or "application/octet-stream"

    return media_bytes, mime_type


async def async_download_media_file_from_gcs(bucket_name: str, blob_path: str) -> tuple[bytes, str]:
    """
    Asynchronously downloads a media file from GCS using a signed URL and returns its bytes and MIME type.

    Args:
        bucket_name (str): The GCS bucket name.
        blob_path (str): The path to the blob in the bucket.

    Returns:
        tuple[bytes, str]: The media bytes and MIME type.
    """
    # Create GCS client and generate signed URL
    client = storage.Client()
    bucket = client.bucket(bucket_name)
    blob = bucket.blob(blob_path)

    url = blob.generate_signed_url(
        version="v4",
        expiration=timedelta(minutes=10),
        method="GET"
    )

    # Try to infer MIME type
    mime_type, _ = mimetypes.guess_type(blob_path)
    if mime_type is None:
        blob.reload()
        mime_type = blob.content_type or "application/octet-stream"

    # Use aiohttp to download the file asynchronously
    async with aiohttp.ClientSession() as session:
        async with session.get(url) as response:
            if response.status != 200:
                raise Exception(f"Failed to download blob: {response.status}")
            media_bytes = await response.read()

    return media_bytes, mime_type


def upload_media_file_to_gcs(
    bucket_name: str, blob_path: str, media_bytes: bytes, mime_type: str
) -> None:
    """
    Uploads media bytes to a specified GCS bucket and blob path.

    Args:
        bucket_name (str): Name of the GCS bucket.
        blob_path (str): Path to the blob (object) within the bucket.
        media_bytes (bytes): The media file bytes to upload.
        mime_type (str): The MIME type of the media file.
    """
    client = storage.Client()
    bucket = client.bucket(bucket_name)
    blob = bucket.blob(blob_path)

    blob.upload_from_string(media_bytes, content_type=mime_type)



def load_gcs_image(gs_url: str, gcs_client: storage.Client) -> typing.Optional[PIlImage]:
    """
    Downloads and loads an image stored in Google Cloud Storage.

    Args:
        gs_url (str): GCS path in the form `gs://bucket_name/path/to/image`.
        gcs_client (storage.Client): An authenticated GCS client instance.

    Returns:
        Optional[PIL.Image.Image]: The downloaded image as a PIL object, or None if loading fails.
    """
    if gcs_client:
        gcs_client = storage.Client()
    parsed = urlparse(gs_url)
    bucket = gcs_client.bucket(parsed.netloc)
    blob = bucket.blob(parsed.path.lstrip("/"))
    img_bytes = blob.download_as_bytes()
    return Image.open(io.BytesIO(img_bytes)).convert("RGB")
