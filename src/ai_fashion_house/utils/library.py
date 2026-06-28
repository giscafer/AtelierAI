"""GCS-backed image library with configurable retention."""

from __future__ import annotations

import base64
import logging
import mimetypes
import os
import uuid
from datetime import datetime, timedelta, timezone

from google.cloud import storage

from ai_fashion_house.utils.gcp_utils import parse_gcs_uri, upload_media_file_to_gcs

logger = logging.getLogger(__name__)

LIBRARY_PREFIX = "library/images"
RETENTION_DAYS = int(os.getenv("LIBRARY_RETENTION_DAYS", "30"))
SIGNED_URL_MINUTES = int(os.getenv("LIBRARY_SIGNED_URL_MINUTES", "60"))
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}

WORKFLOW_LABELS = {
    "lace_visual": "Lace Visual Director",
    "garment_three_view": "Garment Three Views",
    "marketing": "Design Studio",
}

MARKETING_LIBRARY_FILES = {"moodboard.png", "generated_image.png"}


def _require_bucket_name() -> str:
    bucket_uri = os.getenv("MEDIA_FILES_BUCKET_GCS_URI")
    if not bucket_uri:
        raise ValueError("MEDIA_FILES_BUCKET_GCS_URI environment variable is not set.")
    bucket_name, _ = parse_gcs_uri(bucket_uri)
    return bucket_name


def _extension_for_mime(mime_type: str) -> str:
    ext = mimetypes.guess_extension(mime_type or "image/png") or ".png"
    if ext == ".jpe":
        ext = ".jpg"
    return ext


def _library_blob_path(mime_type: str) -> str:
    now = datetime.now(timezone.utc)
    ext = _extension_for_mime(mime_type)
    return f"{LIBRARY_PREFIX}/{now:%Y/%m/%d}/{uuid.uuid4().hex}{ext}"


def _library_item_proxy_url(blob_name: str) -> str:
    """Same-origin proxy URL when GCS signed URLs are unavailable (local user ADC)."""
    from urllib.parse import quote

    encoded = "/".join(quote(part, safe="") for part in blob_name.split("/"))
    return f"/api/library/items/{encoded}/content"


def _item_access_url(blob: storage.Blob) -> str:
    """Prefer signed GCS URLs; fall back to API proxy for user ADC / Cloud Run default creds."""
    try:
        return blob.generate_signed_url(
            version="v4",
            expiration=timedelta(minutes=SIGNED_URL_MINUTES),
            method="GET",
        )
    except AttributeError:
        logger.debug("Signed URL unavailable for %s; using API proxy", blob.name)
        return _library_item_proxy_url(blob.name)


def _blob_to_item(blob: storage.Blob, bucket_name: str) -> dict | None:
    if blob.name.endswith("/"):
        return None

    ext = os.path.splitext(blob.name)[1].lower()
    if ext not in IMAGE_EXTENSIONS:
        return None

    mime_type = blob.content_type or mimetypes.guess_type(blob.name)[0] or "image/octet-stream"
    if not mime_type.startswith("image/"):
        return None

    metadata = blob.metadata or {}
    created_at = blob.time_created
    if created_at and created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)

    url = _item_access_url(blob)

    return {
        "id": blob.name,
        "url": url,
        "workflow": metadata.get("workflow", "unknown"),
        "section_name": metadata.get("section_name", ""),
        "section_key": metadata.get("section_key", ""),
        "caption": metadata.get("caption", ""),
        "filename": metadata.get("source_filename", os.path.basename(blob.name)),
        "mime_type": mime_type,
        "created_at": created_at.isoformat() if created_at else None,
        "session_id": metadata.get("session_id", ""),
        "gcs_uri": f"gs://{bucket_name}/{blob.name}",
        "favorite": metadata.get("favorite") == "true",
        "notes": metadata.get("notes", ""),
    }


def _validate_library_item_id(item_id: str) -> str:
    """Ensure the blob path is under the library prefix."""
    normalized = item_id.strip().lstrip("/")
    if not normalized.startswith(f"{LIBRARY_PREFIX}/"):
        raise ValueError("Invalid library item id.")
    if ".." in normalized.split("/"):
        raise ValueError("Invalid library item id.")
    return normalized


def get_library_item(item_id: str) -> dict:
    """Fetch a single library item by blob path."""
    blob_path = _validate_library_item_id(item_id)
    bucket_name = _require_bucket_name()
    client = storage.Client()
    blob = client.bucket(bucket_name).blob(blob_path)
    if not blob.exists():
        raise FileNotFoundError(f"Library item not found: {blob_path}")
    blob.reload()
    item = _blob_to_item(blob, bucket_name)
    if not item:
        raise ValueError(f"Not a library image: {blob_path}")
    return item


def read_library_item_content(item_id: str) -> tuple[bytes, str]:
    """Download library image bytes for the API content proxy."""
    blob_path = _validate_library_item_id(item_id)
    bucket_name = _require_bucket_name()
    client = storage.Client()
    blob = client.bucket(bucket_name).blob(blob_path)
    if not blob.exists():
        raise FileNotFoundError(f"Library item not found: {blob_path}")
    blob.reload()

    ext = os.path.splitext(blob.name)[1].lower()
    if ext not in IMAGE_EXTENSIONS:
        raise ValueError(f"Not a library image: {blob_path}")

    mime_type = blob.content_type or mimetypes.guess_type(blob.name)[0] or "image/octet-stream"
    if not mime_type.startswith("image/"):
        raise ValueError(f"Not a library image: {blob_path}")

    return blob.download_as_bytes(), mime_type


def delete_library_item(item_id: str) -> None:
    """Delete an image from the library."""
    blob_path = _validate_library_item_id(item_id)
    bucket_name = _require_bucket_name()
    client = storage.Client()
    blob = client.bucket(bucket_name).blob(blob_path)
    if not blob.exists():
        raise FileNotFoundError(f"Library item not found: {blob_path}")
    blob.delete()
    logger.info("Deleted library item: %s", blob_path)


def update_library_item(
    item_id: str,
    *,
    caption: str | None = None,
    notes: str | None = None,
    favorite: bool | None = None,
) -> dict:
    """Update editable metadata on a library item."""
    blob_path = _validate_library_item_id(item_id)
    bucket_name = _require_bucket_name()
    client = storage.Client()
    blob = client.bucket(bucket_name).blob(blob_path)
    if not blob.exists():
        raise FileNotFoundError(f"Library item not found: {blob_path}")
    blob.reload()

    metadata = dict(blob.metadata or {})
    if caption is not None:
        metadata["caption"] = caption
    if notes is not None:
        metadata["notes"] = notes
    if favorite is not None:
        metadata["favorite"] = "true" if favorite else "false"

    blob.metadata = metadata
    blob.patch()
    blob.reload()

    item = _blob_to_item(blob, bucket_name)
    if not item:
        raise ValueError(f"Not a library image: {blob_path}")
    logger.info("Updated library item: %s", blob_path)
    return item


def save_image_to_library(
    *,
    image_bytes: bytes,
    mime_type: str,
    workflow: str,
    section_name: str = "",
    section_key: str = "",
    caption: str = "",
    filename: str = "",
    session_id: str = "",
) -> dict:
    """Persist a generated image under the library prefix with metadata."""
    bucket_name = _require_bucket_name()
    blob_path = _library_blob_path(mime_type)

    upload_media_file_to_gcs(bucket_name, blob_path, image_bytes, mime_type)

    client = storage.Client()
    blob = client.bucket(bucket_name).blob(blob_path)
    blob.metadata = {
        "workflow": workflow,
        "section_name": section_name,
        "section_key": section_key,
        "caption": caption,
        "source_filename": filename,
        "session_id": session_id,
    }
    blob.patch()

    item = _blob_to_item(blob, bucket_name)
    if not item:
        raise RuntimeError(f"Failed to build library item for {blob_path}")
    logger.info("Saved image to library: %s (workflow=%s)", blob_path, workflow)
    return item


def list_library_items(
    *,
    days: int | None = None,
    workflow: str | None = None,
    favorites_only: bool = False,
    search: str | None = None,
    limit: int = 200,
) -> list[dict]:
    """List library images created within the retention window."""
    bucket_name = _require_bucket_name()
    retention_days = days if days is not None else RETENTION_DAYS
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    search_lower = search.strip().lower() if search else ""

    client = storage.Client()
    blobs = client.list_blobs(bucket_name, prefix=f"{LIBRARY_PREFIX}/")

    items: list[dict] = []
    for blob in blobs:
        created_at = blob.time_created
        if created_at:
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=timezone.utc)
            if created_at < cutoff:
                continue

        blob.reload()
        item = _blob_to_item(blob, bucket_name)
        if not item:
            continue
        if workflow and item["workflow"] != workflow:
            continue
        if favorites_only and not item.get("favorite"):
            continue
        if search_lower:
            haystack = " ".join([
                item.get("caption", ""),
                item.get("section_name", ""),
                item.get("filename", ""),
                item.get("notes", ""),
            ]).lower()
            if search_lower not in haystack:
                continue
        items.append(item)

    items.sort(key=lambda x: x.get("created_at") or "", reverse=True)
    return items[:limit]


def persist_artifacts_to_library(
    artifacts: list[dict],
    *,
    workflow: str,
    session_id: str = "",
) -> list[dict]:
    """Save image artifacts from a workflow run to the library (videos excluded)."""
    saved: list[dict] = []
    for artifact in artifacts:
        mime_type = artifact.get("mime_type", "")
        if not mime_type.startswith("image/"):
            continue

        filename = artifact.get("filename", "")
        if workflow == "marketing" and filename not in MARKETING_LIBRARY_FILES:
            continue

        content_b64 = artifact.get("content")
        if not content_b64:
            continue

        try:
            image_bytes = base64.b64decode(content_b64)
            item = save_image_to_library(
                image_bytes=image_bytes,
                mime_type=mime_type,
                workflow=workflow,
                section_name=artifact.get("section_name", ""),
                section_key=artifact.get("section_key", ""),
                caption=artifact.get("caption", filename),
                filename=filename,
                session_id=session_id,
            )
            saved.append(item)
        except Exception as exc:
            logger.warning("Failed to save %s to library: %s", filename, exc)
    return saved
