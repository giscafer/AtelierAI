"""GCS-backed image library with configurable retention."""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import mimetypes
import os
import time
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from google.cloud import storage

from ai_fashion_house.utils.gcp_utils import (
    generate_blob_get_signed_url,
    parse_gcs_uri,
    upload_media_file_to_gcs,
)

logger = logging.getLogger(__name__)

LIBRARY_PREFIX = "library/images"
LIBRARY_VIDEO_PREFIX = "library/videos"
LIBRARY_USER_PREFIX = "library/users"
LIBRARY_MEDIA_PREFIXES = (LIBRARY_PREFIX, LIBRARY_VIDEO_PREFIX)
RETENTION_DAYS = int(os.getenv("LIBRARY_RETENTION_DAYS", "30"))
# Public gallery items are retained permanently (no listing age cutoff).
PUBLIC_RETENTION_DAYS = 0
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
DESIGN_BRIEF_MAX_LENGTH = 1000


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


def _user_library_image_prefix(user_id: str) -> str:
    return f"{LIBRARY_USER_PREFIX}/{user_id}/images"


def _user_library_video_prefix(user_id: str) -> str:
    return f"{LIBRARY_USER_PREFIX}/{user_id}/videos"


def _listing_cutoff(retention_days: int) -> datetime | None:
    """Return age cutoff for library listing, or None when retention is permanent."""
    if retention_days <= 0:
        return None
    return datetime.now(timezone.utc) - timedelta(days=retention_days)


def _owner_user_id_from_blob_name(blob_name: str) -> str | None:
    """Extract user id from library/users/{uid}/images|videos/... paths."""
    parts = blob_name.split("/")
    if len(parts) >= 3 and parts[0] == "library" and parts[1] == "users":
        return parts[2]
    return None


def _library_blob_path(mime_type: str, user_id: str | None = None) -> str:
    now = datetime.now(timezone.utc)
    ext = _extension_for_mime(mime_type)
    if user_id:
        return f"{_user_library_image_prefix(user_id)}/{now:%Y/%m/%d}/{uuid.uuid4().hex}{ext}"
    return f"{LIBRARY_PREFIX}/{now:%Y/%m/%d}/{uuid.uuid4().hex}{ext}"


def _library_video_blob_path(mime_type: str, user_id: str | None = None) -> str:
    now = datetime.now(timezone.utc)
    ext = mimetypes.guess_extension(mime_type or "video/mp4") or ".mp4"
    if ext == ".jpe":
        ext = ".mp4"
    if user_id:
        return f"{_user_library_video_prefix(user_id)}/{now:%Y/%m/%d}/{uuid.uuid4().hex}{ext}"
    return f"{LIBRARY_VIDEO_PREFIX}/{now:%Y/%m/%d}/{uuid.uuid4().hex}{ext}"


def _content_access_secret() -> str:
    secret = os.getenv("LIBRARY_CONTENT_SECRET")
    if secret:
        return secret
    project = os.getenv("GOOGLE_CLOUD_PROJECT") or "local-dev"
    return f"atelier-library-{project}"


def sign_library_content_access(blob_name: str) -> str:
    """Short-lived HMAC token so <img>/<video> can load API-proxied library media."""
    exp = int(time.time()) + SIGNED_URL_MINUTES * 60
    payload = f"{blob_name}:{exp}"
    sig = hmac.new(
        _content_access_secret().encode(),
        payload.encode(),
        hashlib.sha256,
    ).hexdigest()
    return f"{exp}.{sig}"


def verify_library_content_access(blob_name: str, token: str) -> bool:
    try:
        exp_str, sig = token.split(".", 1)
        exp = int(exp_str)
    except ValueError:
        return False
    if exp < int(time.time()):
        return False
    payload = f"{blob_name}:{exp}"
    expected = hmac.new(
        _content_access_secret().encode(),
        payload.encode(),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, sig)


def _library_item_proxy_url(blob_name: str) -> str:
    """Same-origin proxy URL when GCS signed URLs are unavailable (local user ADC)."""
    encoded = "/".join(quote(part, safe="") for part in blob_name.split("/"))
    access = sign_library_content_access(blob_name)
    return f"/api/library/items/{encoded}/content?access={quote(access, safe='.')}"


def _library_use_api_proxy() -> bool:
    """Same-origin /api/library/... URLs (Plan A: Cloudflare 主站 + API 代理，不走 GCS 直链)."""
    return os.getenv("LIBRARY_USE_API_PROXY", "").lower() in ("1", "true", "yes")


def _item_access_url(blob: storage.Blob) -> str:
    """Prefer signed GCS URLs; fall back to same-origin proxy. Force proxy when LIBRARY_USE_API_PROXY=1."""
    if _library_use_api_proxy():
        return _library_item_proxy_url(blob.name)
    try:
        return generate_blob_get_signed_url(blob, expiration_minutes=SIGNED_URL_MINUTES)
    except AttributeError:
        logger.debug("Signed URL unavailable for %s; using API proxy", blob.name)
        return _library_item_proxy_url(blob.name)
    except Exception as exc:
        logger.warning("Signed URL generation failed for %s: %s; using API proxy", blob.name, exc)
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

    owner_user_id = _owner_user_id_from_blob_name(blob.name) or metadata.get("user_id") or None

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
        "owner_user_id": owner_user_id,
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
    owner_user_id = _owner_user_id_from_blob_name(blob.name) or metadata.get("user_id") or None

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
        "public": metadata.get("public") == "true",
        "notes": metadata.get("notes", ""),
        "design_brief": metadata.get("design_brief", ""),
        "linked_video": None,
        "media_type": "image",
        "owner_user_id": owner_user_id,
    }


def _validate_library_media_id(item_id: str) -> str:
    """Ensure the blob path is under a library prefix."""
    normalized = item_id.strip().lstrip("/")
    legacy = any(normalized.startswith(f"{prefix}/") for prefix in LIBRARY_MEDIA_PREFIXES)
    user_scoped = normalized.startswith(f"{LIBRARY_USER_PREFIX}/")
    if not legacy and not user_scoped:
        raise ValueError("Invalid library item id.")
    if ".." in normalized.split("/"):
        raise ValueError("Invalid library item id.")
    return normalized


def _blob_belongs_to_user(blob_name: str, user_id: str | None) -> bool:
    if not user_id:
        return True
    user_prefix = f"{LIBRARY_USER_PREFIX}/{user_id}/"
    if blob_name.startswith(user_prefix):
        return True
    # Legacy anonymous blobs are hidden from regular users
    return False


def _is_library_media_public(blob_path: str, *, blob: storage.Blob | None = None) -> bool:
    """True when blob metadata marks public, or video is linked to a public source image."""
    if blob is None:
        bucket_name = _require_bucket_name()
        client = storage.Client()
        blob = client.bucket(bucket_name).blob(blob_path)
        if not blob.exists():
            return False
        blob.reload()

    metadata = blob.metadata or {}
    if metadata.get("public") == "true":
        return True

    source_id = metadata.get("source_image_id", "")
    if source_id and "/videos/" in blob_path:
        return _is_library_media_public(source_id)
    return False


def _assert_library_read_access(blob_path: str, user_id: str | None, *, blob: storage.Blob | None = None) -> None:
    if not user_id:
        return
    if _blob_belongs_to_user(blob_path, user_id):
        return
    if _is_library_media_public(blob_path, blob=blob):
        return
    raise PermissionError("Library item access denied.")


def _normalize_library_image_id(item_id: str) -> str:
    normalized = item_id.strip().lstrip("/")
    is_legacy = normalized.startswith(f"{LIBRARY_PREFIX}/")
    is_user = normalized.startswith(f"{LIBRARY_USER_PREFIX}/") and "/images/" in normalized
    if not is_legacy and not is_user:
        raise ValueError("Invalid library item id.")
    if ".." in normalized.split("/"):
        raise ValueError("Invalid library item id.")
    return normalized


def _validate_library_item_read(item_id: str, user_id: str | None = None) -> str:
    """Ensure blob path is a library image and the caller may read it."""
    normalized = _normalize_library_image_id(item_id)
    _assert_library_read_access(normalized, user_id)
    return normalized


def _validate_library_item_id(item_id: str, user_id: str | None = None) -> str:
    """Ensure the blob path is under an image library prefix and owned by user."""
    normalized = _normalize_library_image_id(item_id)
    if user_id and not _blob_belongs_to_user(normalized, user_id):
        raise PermissionError("Library item access denied.")
    return normalized


def _validate_library_video_id(item_id: str, user_id: str | None = None) -> str:
    """Ensure the blob path is under a video library prefix and owned by user."""
    normalized = item_id.strip().lstrip("/")
    is_legacy = normalized.startswith(f"{LIBRARY_VIDEO_PREFIX}/")
    is_user = normalized.startswith(f"{LIBRARY_USER_PREFIX}/") and "/videos/" in normalized
    if not is_legacy and not is_user:
        raise ValueError("Invalid library video id.")
    if ".." in normalized.split("/"):
        raise ValueError("Invalid library video id.")
    if user_id and not _blob_belongs_to_user(normalized, user_id):
        raise PermissionError("Library item access denied.")
    return normalized


def get_library_item(item_id: str, *, user_id: str | None = None) -> dict:
    """Fetch a single library item by blob path."""
    blob_path = _validate_library_item_read(item_id, user_id)
    bucket_name = _require_bucket_name()
    client = storage.Client()
    blob = client.bucket(bucket_name).blob(blob_path)
    if not blob.exists():
        raise FileNotFoundError(f"Library item not found: {blob_path}")
    blob.reload()
    item = _blob_to_item(blob, bucket_name)
    if not item:
        raise ValueError(f"Not a library image: {blob_path}")
    item["linked_video"] = get_latest_video_for_source_image(item["id"], user_id=user_id)
    return item


def read_library_item_content(item_id: str, *, user_id: str | None = None) -> tuple[bytes, str]:
    """Download library media bytes for the API content proxy."""
    blob_path = _validate_library_media_id(item_id)
    bucket_name = _require_bucket_name()
    client = storage.Client()
    blob = client.bucket(bucket_name).blob(blob_path)
    if not blob.exists():
        raise FileNotFoundError(f"Library item not found: {blob_path}")
    blob.reload()
    _assert_library_read_access(blob_path, user_id, blob=blob)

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


def delete_videos_for_source_image(source_image_id: str, *, user_id: str | None = None) -> None:
    """Delete all library videos linked to a source image."""
    for video in list_videos_for_source_image(source_image_id, user_id=user_id):
        delete_library_video(video["id"], user_id=user_id)


def delete_library_video(item_id: str, *, user_id: str | None = None) -> None:
    """Delete a video from the library."""
    blob_path = _validate_library_video_id(item_id, user_id)
    bucket_name = _require_bucket_name()
    client = storage.Client()
    blob = client.bucket(bucket_name).blob(blob_path)
    if not blob.exists():
        raise FileNotFoundError(f"Library video not found: {blob_path}")
    blob.delete()
    logger.info("Deleted library video: %s", blob_path)


def delete_library_item(item_id: str, *, user_id: str | None = None) -> None:
    """Delete an image from the library and its linked videos."""
    delete_videos_for_source_image(item_id, user_id=user_id)
    blob_path = _validate_library_item_id(item_id, user_id)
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
    user_id: str | None = None,
    caption: str | None = None,
    notes: str | None = None,
    favorite: bool | None = None,
    public: bool | None = None,
) -> dict:
    """Update editable metadata on a library item."""
    blob_path = _validate_library_item_id(item_id, user_id)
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
    if public is not None:
        metadata["public"] = "true" if public else "false"

    blob.metadata = metadata
    blob.patch()
    blob.reload()

    item = _blob_to_item(blob, bucket_name)
    if not item:
        raise ValueError(f"Not a library image: {blob_path}")
    item["linked_video"] = get_latest_video_for_source_image(item["id"], user_id=user_id)
    logger.info("Updated library item: %s", blob_path)
    return item


def save_image_to_library(
    *,
    image_bytes: bytes,
    mime_type: str,
    workflow: str,
    user_id: str | None = None,
    section_name: str = "",
    section_key: str = "",
    caption: str = "",
    filename: str = "",
    session_id: str = "",
    design_brief: str = "",
) -> dict:
    """Persist a generated image under the library prefix with metadata."""
    bucket_name = _require_bucket_name()
    blob_path = _library_blob_path(mime_type, user_id)

    upload_media_file_to_gcs(bucket_name, blob_path, image_bytes, mime_type)

    client = storage.Client()
    blob = client.bucket(bucket_name).blob(blob_path)
    metadata = {
        "workflow": workflow,
        "section_name": section_name,
        "section_key": section_key,
        "caption": caption,
        "source_filename": filename,
        "session_id": session_id,
        "user_id": user_id or "",
    }
    if design_brief:
        metadata["design_brief"] = design_brief[:DESIGN_BRIEF_MAX_LENGTH]
    blob.metadata = metadata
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
    user_id: str | None = None,
    source_image_id: str = "",
    session_id: str = "",
    scene_description: str = "",
    filename: str = "fabric_weaver_video.mp4",
    section_name: str = "动态展示视频",
) -> dict:
    """Persist a generated video under the library videos prefix."""
    bucket_name = _require_bucket_name()
    blob_path = _library_video_blob_path(mime_type, user_id)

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
        "user_id": user_id or "",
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
    user_id: str | None = None,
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
        user_id=user_id,
        source_image_id=source_image_id,
        session_id=session_id,
        scene_description=scene_description,
        filename=artifact.get("filename", "video.mp4"),
        section_name=artifact.get("section_name", "动态展示视频"),
    )


def list_library_videos(
    *,
    user_id: str | None = None,
    all_users: bool = False,
    days: int | None = None,
    limit: int = 200,
) -> list[dict]:
    """List library videos within the retention window."""
    bucket_name = _require_bucket_name()
    retention_days = days if days is not None else RETENTION_DAYS
    cutoff = _listing_cutoff(retention_days)

    client = storage.Client()
    if all_users:
        prefixes = [f"{LIBRARY_USER_PREFIX}/"]
    elif user_id:
        prefixes = [f"{_user_library_video_prefix(user_id)}/"]
    else:
        prefixes = [f"{LIBRARY_VIDEO_PREFIX}/"]

    videos: list[dict] = []
    for prefix in prefixes:
        blobs = client.list_blobs(bucket_name, prefix=prefix)
        for blob in blobs:
            if all_users and "/videos/" not in blob.name:
                continue
            created_at = blob.time_created
            if created_at and cutoff:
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


def list_videos_for_source_image(source_image_id: str, *, user_id: str | None = None) -> list[dict]:
    """Return videos linked to a specific library image (newest first)."""
    if not source_image_id:
        return []
    owner_id = _owner_user_id_from_blob_name(source_image_id)
    scoped_user_id = owner_id or user_id
    video_days = PUBLIC_RETENTION_DAYS if _is_library_media_public(source_image_id) else RETENTION_DAYS
    return [
        video for video in list_library_videos(user_id=scoped_user_id, days=video_days, limit=500)
        if video.get("source_image_id") == source_image_id
    ]


def get_latest_video_for_source_image(source_image_id: str, *, user_id: str | None = None) -> dict | None:
    """Return the newest library video for a source image, if any."""
    videos = list_videos_for_source_image(source_image_id, user_id=user_id)
    return videos[0] if videos else None


def find_library_image_by_session_and_filename(
    session_id: str,
    filename: str,
    *,
    user_id: str | None = None,
) -> dict | None:
    """Find a library image by workflow session and original artifact filename."""
    if not session_id or not filename:
        return None
    for item in list_library_items(user_id=user_id, days=RETENTION_DAYS, limit=500):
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
    user_id: str | None = None,
    all_users: bool = False,
    public_only: bool = False,
    days: int | None = None,
    workflow: str | None = None,
    favorites_only: bool = False,
    search: str | None = None,
    limit: int = 200,
) -> list[dict]:
    """List library images created within the retention window."""
    bucket_name = _require_bucket_name()
    if public_only:
        retention_days = PUBLIC_RETENTION_DAYS
    else:
        retention_days = days if days is not None else RETENTION_DAYS
    cutoff = _listing_cutoff(retention_days)
    search_lower = search.strip().lower() if search else ""

    client = storage.Client()
    if public_only or all_users:
        prefixes = [f"{LIBRARY_USER_PREFIX}/"]
    elif user_id:
        prefixes = [f"{_user_library_image_prefix(user_id)}/"]
    else:
        prefixes = [f"{LIBRARY_PREFIX}/"]

    items: list[dict] = []
    for prefix in prefixes:
        blobs = client.list_blobs(bucket_name, prefix=prefix)
        for blob in blobs:
            if (public_only or all_users) and "/images/" not in blob.name:
                continue
            created_at = blob.time_created
            if created_at and cutoff:
                if created_at.tzinfo is None:
                    created_at = created_at.replace(tzinfo=timezone.utc)
                if created_at < cutoff:
                    blob.reload()
                    if (blob.metadata or {}).get("public") != "true":
                        continue

            blob.reload()
            item = _blob_to_item(blob, bucket_name)
            if not item:
                continue
            if public_only and not item.get("public"):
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
                    item.get("design_brief", ""),
                    item.get("owner_user_id", ""),
                    item.get("owner_email", ""),
                ]).lower()
                if search_lower not in haystack:
                    continue
            items.append(item)

    items.sort(key=lambda x: x.get("created_at") or "", reverse=True)
    items = items[:limit]
    videos = list_library_videos(
        user_id=user_id if not (public_only or all_users) else None,
        all_users=public_only or all_users,
        days=retention_days,
        limit=limit,
    )
    if public_only:
        public_ids = {item["id"] for item in items}
        videos = [video for video in videos if video.get("source_image_id") in public_ids]
    return enrich_items_with_linked_videos(items, videos)


def persist_artifacts_to_library(
    artifacts: list[dict],
    *,
    workflow: str,
    user_id: str | None = None,
    session_id: str = "",
    design_brief: str = "",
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
                user_id=user_id,
                section_name=artifact.get("section_name", ""),
                section_key=artifact.get("section_key", ""),
                caption=artifact.get("caption", filename),
                filename=filename,
                session_id=session_id,
                design_brief=design_brief,
            )
            saved.append(item)
        except Exception as exc:
            logger.warning("Failed to save %s to library: %s", filename, exc)
    return saved
