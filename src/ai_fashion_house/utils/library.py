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
LIBRARY_VIDEO_PREFIX = "library/videos"
LIBRARY_MEDIA_PREFIXES = (LIBRARY_PREFIX, LIBRARY_VIDEO_PREFIX)
RETENTION_DAYS = int(os.getenv("LIBRARY_RETENTION_DAYS", "30"))
SIGNED_URL_MINUTES = int(os.getenv("LIBRARY_SIGNED_URL_MINUTES", "60"))
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
VIDEO_EXTENSIONS = {".mp4", ".webm", ".mov"}

WORKFLOW_LABELS = {
    "fabric_weaver": "Panorama Weaver",
    "lace_visual": "Panorama Weaver",  # legacy library metadata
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


def _library_video_blob_path(mime_type: str) -> str:
    now = datetime.now(timezone.utc)
    ext = mimetypes.guess_extension(mime_type or "video/mp4") or ".mp4"
    if ext == ".jpe":
        ext = ".mp4"
    return f"{LIBRARY_VIDEO_PREFIX}/{now:%Y/%m/%d}/{uuid.uuid4().hex}{ext}"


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


def _blob_to_video_item(blob: storage.Blob, bucket_name: str) -> dict | None:
    if blob.name.endswith("/"):
        return None

    ext = os.path.splitext(blob.name)[1].lower()
    if ext not in VIDEO_EXTENSIONS:
        return None

    mime_type = blob.content_type or mimetypes.guess_type(blob.name)[0] or "video/mp4"
    if not mime_type.startswith("video/"):
        return None

    metadata = blob.metadata or {}
    created_at = blob.time_created
    if created_at and created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)

    return {
        "id": blob.name,
        "url": _item_access_url(blob),
        "workflow": metadata.get("workflow", "unknown"),
        "section_name": metadata.get("section_name", "动态展示视频"),
        "caption": metadata.get("caption", ""),
        "filename": metadata.get("source_filename", os.path.basename(blob.name)),
        "mime_type": mime_type,
        "created_at": created_at.isoformat() if created_at else None,
        "session_id": metadata.get("session_id", ""),
        "source_image_id": metadata.get("source_image_id", ""),
        "scene_description": metadata.get("scene_description", ""),
        "gcs_uri": f"gs://{bucket_name}/{blob.name}",
        "media_type": "video",
    }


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
        "linked_video": None,
        "media_type": "image",
    }


def _validate_library_media_id(item_id: str) -> str:
    """Ensure the blob path is under a library prefix."""
    normalized = item_id.strip().lstrip("/")
    if not any(normalized.startswith(f"{prefix}/") for prefix in LIBRARY_MEDIA_PREFIXES):
        raise ValueError("Invalid library item id.")
    if ".." in normalized.split("/"):
        raise ValueError("Invalid library item id.")
    return normalized


def _validate_library_item_id(item_id: str) -> str:
    """Ensure the blob path is under the image library prefix."""
    normalized = item_id.strip().lstrip("/")
    if not normalized.startswith(f"{LIBRARY_PREFIX}/"):
        raise ValueError("Invalid library item id.")
    if ".." in normalized.split("/"):
        raise ValueError("Invalid library item id.")
    return normalized


def _validate_library_video_id(item_id: str) -> str:
    """Ensure the blob path is under the video library prefix."""
    normalized = item_id.strip().lstrip("/")
    if not normalized.startswith(f"{LIBRARY_VIDEO_PREFIX}/"):
        raise ValueError("Invalid library video id.")
    if ".." in normalized.split("/"):
        raise ValueError("Invalid library video id.")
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
    item["linked_video"] = get_latest_video_for_source_image(item["id"])
    return item


def read_library_item_content(item_id: str) -> tuple[bytes, str]:
    """Download library media bytes for the API content proxy."""
    blob_path = _validate_library_media_id(item_id)
    bucket_name = _require_bucket_name()
    client = storage.Client()
    blob = client.bucket(bucket_name).blob(blob_path)
    if not blob.exists():
        raise FileNotFoundError(f"Library item not found: {blob_path}")
    blob.reload()

    ext = os.path.splitext(blob.name)[1].lower()
    is_image = ext in IMAGE_EXTENSIONS
    is_video = ext in VIDEO_EXTENSIONS
    if not is_image and not is_video:
        raise ValueError(f"Unsupported library media: {blob_path}")

    mime_type = blob.content_type or mimetypes.guess_type(blob.name)[0] or "application/octet-stream"
    if is_image and not mime_type.startswith("image/"):
        raise ValueError(f"Not a library image: {blob_path}")
    if is_video and not mime_type.startswith("video/"):
        raise ValueError(f"Not a library video: {blob_path}")

    return blob.download_as_bytes(), mime_type


def delete_videos_for_source_image(source_image_id: str) -> None:
    """Delete all library videos linked to a source image."""
    for video in list_videos_for_source_image(source_image_id):
        delete_library_video(video["id"])


def delete_library_video(item_id: str) -> None:
    """Delete a video from the library."""
    blob_path = _validate_library_video_id(item_id)
    bucket_name = _require_bucket_name()
    client = storage.Client()
    blob = client.bucket(bucket_name).blob(blob_path)
    if not blob.exists():
        raise FileNotFoundError(f"Library video not found: {blob_path}")
    blob.delete()
    logger.info("Deleted library video: %s", blob_path)


def delete_library_item(item_id: str) -> None:
    """Delete an image from the library and its linked videos."""
    delete_videos_for_source_image(item_id)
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
    item["linked_video"] = get_latest_video_for_source_image(item["id"])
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


def save_video_to_library(
    *,
    video_bytes: bytes,
    mime_type: str,
    workflow: str,
    source_image_id: str = "",
    session_id: str = "",
    scene_description: str = "",
    filename: str = "fabric_weaver_video.mp4",
    section_name: str = "动态展示视频",
) -> dict:
    """Persist a generated video under the library videos prefix."""
    bucket_name = _require_bucket_name()
    blob_path = _library_video_blob_path(mime_type)

    upload_media_file_to_gcs(bucket_name, blob_path, video_bytes, mime_type)

    client = storage.Client()
    blob = client.bucket(bucket_name).blob(blob_path)
    blob.metadata = {
        "workflow": workflow,
        "section_name": section_name,
        "caption": scene_description or filename,
        "source_filename": filename,
        "session_id": session_id,
        "source_image_id": source_image_id,
        "scene_description": scene_description,
    }
    blob.patch()

    item = _blob_to_video_item(blob, bucket_name)
    if not item:
        raise RuntimeError(f"Failed to build library video item for {blob_path}")
    logger.info(
        "Saved video to library: %s (workflow=%s, source=%s)",
        blob_path,
        workflow,
        source_image_id or session_id,
    )
    return item


def persist_video_artifact_to_library(
    artifact: dict,
    *,
    workflow: str,
    source_image_id: str = "",
    session_id: str = "",
    scene_description: str = "",
) -> dict:
    """Save a video artifact payload to the library."""
    mime_type = artifact.get("mime_type", "")
    if not mime_type.startswith("video/"):
        raise ValueError("Artifact is not a video.")

    content_b64 = artifact.get("content")
    if not content_b64:
        raise ValueError("Missing video content.")

    video_bytes = base64.b64decode(content_b64)
    return save_video_to_library(
        video_bytes=video_bytes,
        mime_type=mime_type,
        workflow=workflow,
        source_image_id=source_image_id,
        session_id=session_id,
        scene_description=scene_description,
        filename=artifact.get("filename", "video.mp4"),
        section_name=artifact.get("section_name", "动态展示视频"),
    )


def list_library_videos(
    *,
    days: int | None = None,
    limit: int = 200,
) -> list[dict]:
    """List library videos within the retention window."""
    bucket_name = _require_bucket_name()
    retention_days = days if days is not None else RETENTION_DAYS
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)

    client = storage.Client()
    blobs = client.list_blobs(bucket_name, prefix=f"{LIBRARY_VIDEO_PREFIX}/")

    videos: list[dict] = []
    for blob in blobs:
        created_at = blob.time_created
        if created_at:
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=timezone.utc)
            if created_at < cutoff:
                continue

        blob.reload()
        item = _blob_to_video_item(blob, bucket_name)
        if item:
            videos.append(item)

    videos.sort(key=lambda x: x.get("created_at") or "", reverse=True)
    return videos[:limit]


def list_videos_for_source_image(source_image_id: str) -> list[dict]:
    """Return videos linked to a specific library image (newest first)."""
    if not source_image_id:
        return []
    return [
        video for video in list_library_videos(days=RETENTION_DAYS, limit=500)
        if video.get("source_image_id") == source_image_id
    ]


def get_latest_video_for_source_image(source_image_id: str) -> dict | None:
    """Return the newest library video for a source image, if any."""
    videos = list_videos_for_source_image(source_image_id)
    return videos[0] if videos else None


def find_library_image_by_session_and_filename(
    session_id: str,
    filename: str,
) -> dict | None:
    """Find a library image by workflow session and original artifact filename."""
    if not session_id or not filename:
        return None
    for item in list_library_items(days=RETENTION_DAYS, limit=500):
        if item.get("session_id") == session_id and item.get("filename") == filename:
            return item
    return None


def enrich_items_with_linked_videos(items: list[dict], videos: list[dict]) -> list[dict]:
    """Attach the newest linked video metadata to each image item."""
    by_source: dict[str, dict] = {}
    for video in videos:
        source_id = video.get("source_image_id")
        if not source_id:
            continue
        current = by_source.get(source_id)
        if not current or (video.get("created_at") or "") > (current.get("created_at") or ""):
            by_source[source_id] = video

    for item in items:
        item["linked_video"] = by_source.get(item["id"])
    return items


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
    items = items[:limit]
    videos = list_library_videos(days=retention_days, limit=limit)
    return enrich_items_with_linked_videos(items, videos)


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
