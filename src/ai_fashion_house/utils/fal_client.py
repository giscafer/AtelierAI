"""fal.ai client for image and video generation."""

from __future__ import annotations

import logging
import os
import time
import uuid
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

import fal_client
import httpx

from ai_fashion_house.config.media_models import (
    ImageModelSpec,
    VideoModelSpec,
    resolve_image_endpoint,
    resolve_video_endpoint,
    validate_image_model_for_request,
)
from ai_fashion_house.utils.gcp_utils import (
    download_media_file_from_gcs,
    parse_gcs_uri,
    resolve_gcs_output_uri,
    signed_url_from_gcs_uri,
    upload_media_file_to_gcs,
)

logger = logging.getLogger(__name__)

_current_image_model: ContextVar[str | None] = ContextVar("fal_image_model", default=None)
_current_video_model: ContextVar[str | None] = ContextVar("fal_video_model", default=None)


class FalGenerationError(Exception):
    """Raised when fal.ai generation fails."""

    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


@dataclass(frozen=True)
class GeneratedVideo:
    """Backward-compatible video result (replaces google.genai.types.Video)."""

    uri: str
    bytes: bytes
    mime_type: str


def set_image_model_context(model_key: str | None) -> None:
    _current_image_model.set(model_key)


def set_video_model_context(model_key: str | None) -> None:
    _current_video_model.set(model_key)


def _resolve_image_model_key(model_key: str | None) -> str | None:
    return model_key or _current_image_model.get()


def _resolve_video_model_key(model_key: str | None) -> str | None:
    return model_key or _current_video_model.get()


def _require_fal_key() -> str:
    key = os.getenv("FAL_KEY", "").strip()
    if not key:
        raise ValueError("FAL_KEY environment variable is not set.")
    return key


def _signed_url_minutes() -> int:
    raw = os.getenv("FAL_SIGNED_URL_MINUTES", "60").strip()
    try:
        return max(5, int(raw))
    except ValueError:
        return 60


def _client_timeout_sec() -> float:
    raw = os.getenv("FAL_CLIENT_TIMEOUT_SEC", "600").strip()
    try:
        return max(60.0, float(raw))
    except ValueError:
        return 600.0


def _image_gen_max_retries() -> int:
    return max(1, int(os.getenv("IMAGE_GEN_MAX_RETRIES", "3")))


def _image_gen_retry_delay_sec() -> float:
    return max(0.0, float(os.getenv("IMAGE_GEN_RETRY_DELAY_SEC", "5")))


def _aspect_ratio_to_flux_image_size(aspect_ratio: str | None) -> str:
    mapping = {
        "1:1": "square_hd",
        "3:4": "portrait_4_3",
        "4:3": "landscape_4_3",
        "9:16": "portrait_16_9",
        "16:9": "landscape_16_9",
    }
    if aspect_ratio and aspect_ratio in mapping:
        return mapping[aspect_ratio]
    return "landscape_4_3"


def _gcs_uri_to_accessible_url(gcs_uri: str) -> str:
    try:
        return signed_url_from_gcs_uri(gcs_uri, expiration_minutes=_signed_url_minutes())
    except Exception as exc:
        logger.warning("Signed URL failed for %s: %s; uploading to fal storage", gcs_uri, exc)
        bucket_name, blob_path = parse_gcs_uri(gcs_uri)
        data, mime_type = download_media_file_from_gcs(bucket_name, blob_path)
        return fal_client.upload(data, content_type=mime_type)


def _inline_bytes_to_url(image_bytes: bytes, mime_type: str) -> str:
    return fal_client.upload(image_bytes, content_type=mime_type)


def _resolve_reference_urls(
    reference_image_uris: list[str] | None,
    reference_images_inline: list[tuple[bytes, str]] | None,
) -> list[str]:
    urls: list[str] = []
    if reference_images_inline:
        for image_bytes, mime_type in reference_images_inline:
            urls.append(_inline_bytes_to_url(image_bytes, mime_type))
    if reference_image_uris:
        for uri in reference_image_uris:
            urls.append(_gcs_uri_to_accessible_url(uri))
    return urls


def _build_image_arguments(
    *,
    spec: ImageModelSpec,
    endpoint: str,
    prompt: str,
    aspect_ratio: str | None,
    reference_urls: list[str],
    reference_part_labels: list[str] | None,
) -> dict[str, Any]:
    effective_prompt = prompt
    if reference_part_labels and reference_urls:
        label_lines = []
        for index, label in enumerate(reference_part_labels[: len(reference_urls)]):
            stripped = (label or "").strip()
            if stripped:
                label_lines.append(f"Reference image {index + 1}: {stripped}")
        if label_lines:
            effective_prompt = f"{effective_prompt}\n\n" + "\n".join(label_lines)

    if "nano-banana" in endpoint:
        args: dict[str, Any] = {
            "prompt": effective_prompt,
            "num_images": 1,
            "output_format": "png",
        }
        if aspect_ratio:
            args["aspect_ratio"] = aspect_ratio
        if reference_urls:
            args["image_urls"] = reference_urls
        return args

    if "flux-pro/kontext" in endpoint or endpoint.endswith("/kontext"):
        if not reference_urls:
            raise ValueError(f"Model '{spec.key}' requires at least one reference image.")
        args = {
            "prompt": effective_prompt,
            "image_url": reference_urls[0],
            "num_images": 1,
            "output_format": "png",
        }
        if aspect_ratio:
            args["aspect_ratio"] = aspect_ratio
        return args

    if endpoint.endswith("flux-2-pro") or "/flux-2-pro" in endpoint:
        if reference_urls:
            raise ValueError(
                f"Model '{spec.key}' does not support reference images. "
                "Choose nano-banana-pro or a Flux Kontext model."
            )
        return {
            "prompt": effective_prompt,
            "image_size": _aspect_ratio_to_flux_image_size(aspect_ratio),
            "output_format": "png",
            "enable_safety_checker": True,
        }

    if reference_urls:
        args = {
            "prompt": effective_prompt,
            "image_urls": reference_urls,
            "num_images": 1,
            "output_format": "png",
        }
    else:
        args = {
            "prompt": effective_prompt,
            "num_images": 1,
            "output_format": "png",
        }
    if aspect_ratio:
        args["aspect_ratio"] = aspect_ratio
    return args


def _build_video_arguments(
    *,
    spec: VideoModelSpec,
    endpoint: str,
    prompt: str,
    image_url: str | None,
    aspect_ratio: str,
    duration_seconds: int,
) -> dict[str, Any]:
    duration = duration_seconds or spec.default_duration

    if "kling-video" in endpoint:
        args: dict[str, Any] = {
            "prompt": prompt,
            "duration": str(duration),
            "generate_audio": False,
            "negative_prompt": "blur, distort, and low quality",
        }
        if image_url and "image-to-video" in endpoint:
            if "/v2.1/" in endpoint:
                args["image_url"] = image_url
            else:
                args["start_image_url"] = image_url
        return args

    if "seedance" in endpoint:
        args = {
            "prompt": prompt,
            "aspect_ratio": aspect_ratio,
            "duration": duration,
            "generate_audio": False,
        }
        if image_url and "image-to-video" in endpoint:
            args["image_url"] = image_url
        return args

    if "luma-dream-machine" in endpoint:
        args = {
            "prompt": prompt,
            "aspect_ratio": aspect_ratio,
            "loop": False,
        }
        if image_url:
            args["image_url"] = image_url
        if "ray-2" in endpoint:
            args["duration"] = f"{duration}s"
            args["resolution"] = "540p"
        return args

    args = {"prompt": prompt}
    if image_url:
        args["image_url"] = image_url
    return args


def _subscribe(endpoint: str, arguments: dict[str, Any]) -> dict[str, Any]:
    _require_fal_key()

    def _on_queue_update(update: Any) -> None:
        if hasattr(update, "logs") and update.logs:
            for log in update.logs:
                message = log.get("message") if isinstance(log, dict) else getattr(log, "message", None)
                if message:
                    logger.debug("fal [%s]: %s", endpoint, message)

    result = fal_client.subscribe(
        endpoint,
        arguments=arguments,
        with_logs=True,
        on_queue_update=_on_queue_update,
        client_timeout=_client_timeout_sec(),
    )
    if isinstance(result, dict):
        return result
    if hasattr(result, "data") and isinstance(result.data, dict):
        return result.data
    raise FalGenerationError(f"Unexpected fal response type from {endpoint}")


def _download_media_url(url: str) -> tuple[bytes, str]:
    timeout = _client_timeout_sec()
    with httpx.Client(follow_redirects=True, timeout=timeout) as client:
        response = client.get(url)
        response.raise_for_status()
        mime = response.headers.get("content-type", "application/octet-stream").split(";")[0]
        return response.content, mime


def _extract_image_from_result(result: dict[str, Any]) -> tuple[bytes, str]:
    images = result.get("images")
    if isinstance(images, list) and images:
        first = images[0]
        if isinstance(first, dict) and first.get("url"):
            return _download_media_url(first["url"])
        if isinstance(first, str):
            return _download_media_url(first)

    image = result.get("image")
    if isinstance(image, dict) and image.get("url"):
        return _download_media_url(image["url"])

    raise FalGenerationError("fal response contained no image URL")


def _extract_video_from_result(result: dict[str, Any]) -> tuple[bytes, str]:
    video = result.get("video")
    if isinstance(video, dict) and video.get("url"):
        return _download_media_url(video["url"])
    if isinstance(video, str):
        return _download_media_url(video)
    raise FalGenerationError("fal response contained no video URL")


def generate_image_from_prompt(
    *,
    prompt: str,
    model_key: str | None = None,
    aspect_ratio: str | None = None,
    output_gcs_uri: str | None = None,
    gcs_blob_path: str | None = None,
    reference_image_uris: list[str] | None = None,
    reference_mime_types: list[str | None] | None = None,
    reference_images_inline: list[tuple[bytes, str]] | None = None,
    reference_part_labels: list[str] | None = None,
    generation_config: Any | None = None,
    client: Any | None = None,
) -> dict[str, Any]:
    """Generate one image via fal.ai and optionally persist to GCS."""
    del reference_mime_types, generation_config, client  # unused; kept for call-site compatibility

    resolved_key = _resolve_image_model_key(model_key)
    has_refs = bool(reference_image_uris or reference_images_inline)
    validate_image_model_for_request(resolved_key, has_references=has_refs)
    spec, endpoint = resolve_image_endpoint(resolved_key, has_references=has_refs)
    reference_urls = _resolve_reference_urls(reference_image_uris, reference_images_inline)
    arguments = _build_image_arguments(
        spec=spec,
        endpoint=endpoint,
        prompt=prompt,
        aspect_ratio=aspect_ratio,
        reference_urls=reference_urls,
        reference_part_labels=reference_part_labels,
    )

    max_retries = _image_gen_max_retries()
    base_delay = _image_gen_retry_delay_sec()
    last_error: Exception | None = None

    for attempt in range(1, max_retries + 1):
        try:
            result = _subscribe(endpoint, arguments)
            image_bytes, mime_type = _extract_image_from_result(result)
            break
        except Exception as exc:
            last_error = exc
            retryable = isinstance(exc, FalGenerationError) and exc.retryable
            if "429" in str(exc) or "rate" in str(exc).lower():
                retryable = True
            if not retryable or attempt >= max_retries:
                raise
            delay = base_delay * attempt
            logger.warning(
                "fal image generation retry %s/%s in %.1fs: %s",
                attempt,
                max_retries,
                delay,
                exc,
            )
            time.sleep(delay)
    else:
        raise RuntimeError(f"Image generation failed: {last_error}")

    gcs_uri = None
    if output_gcs_uri:
        blob_path = gcs_blob_path or f"generated/{uuid.uuid4()}.png"
        gcs_uri = resolve_gcs_output_uri(output_gcs_uri, blob_path)
        bucket_name, blob = parse_gcs_uri(gcs_uri)
        upload_media_file_to_gcs(bucket_name, blob, image_bytes, mime_type)

    return {"bytes": image_bytes, "mime_type": mime_type, "gcs_uri": gcs_uri}


def generate_video_from_prompt(
    prompt: str,
    *,
    gcs_image_uri: str | None = None,
    image_mime_type: str = "image/png",
    model_key: str | None = None,
    output_gcs_uri: str | None = None,
    aspect_ratio: str = "16:9",
    duration_seconds: int = 8,
    client: Any | None = None,
) -> GeneratedVideo:
    """Generate a video with fal.ai; download and optionally upload to GCS."""
    del image_mime_type, client

    resolved_key = _resolve_video_model_key(model_key)
    image_to_video = bool(gcs_image_uri)
    spec, endpoint = resolve_video_endpoint(resolved_key, image_to_video=image_to_video)

    image_url = None
    if gcs_image_uri:
        image_url = _gcs_uri_to_accessible_url(gcs_image_uri)

    arguments = _build_video_arguments(
        spec=spec,
        endpoint=endpoint,
        prompt=prompt,
        image_url=image_url,
        aspect_ratio=aspect_ratio or spec.default_aspect_ratio,
        duration_seconds=duration_seconds or spec.default_duration,
    )

    result = _subscribe(endpoint, arguments)
    video_bytes, mime_type = _extract_video_from_result(result)

    bucket_uri = output_gcs_uri or os.getenv("MEDIA_FILES_BUCKET_GCS_URI")
    if not bucket_uri:
        raise ValueError("MEDIA_FILES_BUCKET_GCS_URI environment variable is not set.")

    blob_path = f"generated/videos/{uuid.uuid4()}.mp4"
    gcs_uri = resolve_gcs_output_uri(bucket_uri, blob_path)
    bucket_name, blob = parse_gcs_uri(gcs_uri)
    upload_media_file_to_gcs(bucket_name, blob, video_bytes, mime_type)

    return GeneratedVideo(uri=gcs_uri, bytes=video_bytes, mime_type=mime_type)


def generate_video_with_fallback(
    prompt: str,
    *,
    gcs_image_uri: str | None = None,
    model_key: str | None = None,
    aspect_ratio: str = "16:9",
    duration_seconds: int = 8,
) -> GeneratedVideo:
    """Image-to-video with text-to-video fallback when supported."""
    try:
        return generate_video_from_prompt(
            prompt,
            gcs_image_uri=gcs_image_uri,
            model_key=model_key,
            aspect_ratio=aspect_ratio,
            duration_seconds=duration_seconds,
        )
    except Exception as exc:
        if not gcs_image_uri:
            raise
        resolved_key = _resolve_video_model_key(model_key)
        try:
            spec = resolve_video_endpoint(resolved_key, image_to_video=False)[0]
        except ValueError:
            logger.warning(
                "Image-to-video failed and model '%s' has no T2V fallback: %s",
                resolved_key,
                exc,
            )
            raise
        if spec.endpoint_t2v is None:
            raise
        logger.warning("Image-to-video failed, retrying text-to-video: %s", exc)
        return generate_video_from_prompt(
            prompt,
            gcs_image_uri=None,
            model_key=model_key,
            aspect_ratio=aspect_ratio,
            duration_seconds=duration_seconds,
        )
