"""Unified Google Gen AI SDK client and model helpers."""

from __future__ import annotations

import logging
import os
import time
import typing
import uuid
from functools import lru_cache

from dotenv import find_dotenv, load_dotenv
from google import genai
from google.genai import types
from google.genai.errors import ClientError

from ai_fashion_house.utils.gcp_utils import (
    download_media_file_from_gcs,
    parse_gcs_uri,
    resolve_gcs_output_uri,
    upload_media_file_to_gcs,
)

load_dotenv(find_dotenv())

logger = logging.getLogger(__name__)

DEFAULT_TEXT_MODEL = "gemini-2.5-flash"
DEFAULT_IMAGE_MODEL = "gemini-2.5-flash-image"
DEFAULT_VIDEO_MODEL = "veo-3.0-generate-preview"
_API_KEY_CLIENT_KEY = "__api_key__"


def use_vertexai() -> bool:
    return os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "").strip().lower() == "1"


def _resolve_vertex_project() -> str:
    project_id = os.getenv("GOOGLE_CLOUD_PROJECT")
    if not project_id:
        raise EnvironmentError("GOOGLE_CLOUD_PROJECT must be set for Vertex AI usage.")
    return project_id


def resolve_vertex_location(*, purpose: str = "default") -> str:
    """Return Vertex region. Image generation may use a dedicated override."""
    if purpose == "image":
        location = os.getenv("GOOGLE_CLOUD_IMAGE_LOCATION") or os.getenv("GOOGLE_CLOUD_LOCATION")
    else:
        location = os.getenv("GOOGLE_CLOUD_LOCATION")
    if not location:
        raise EnvironmentError(
            "GOOGLE_CLOUD_LOCATION must be set for Vertex AI usage."
        )
    return location


@lru_cache(maxsize=8)
def _get_genai_client_cached(location_key: str) -> genai.Client:
    """Cached Gen AI client keyed by Vertex region or API-key mode."""
    if location_key == _API_KEY_CLIENT_KEY:
        api_key = os.getenv("GOOGLE_API_KEY")
        if not api_key:
            raise EnvironmentError("GOOGLE_API_KEY must be set when not using Vertex AI.")
        return genai.Client(api_key=api_key)

    project_id = _resolve_vertex_project()
    logger.info("Initializing Gen AI client for Vertex location: %s", location_key)
    return genai.Client(vertexai=True, project=project_id, location=location_key)


@lru_cache(maxsize=1)
def get_genai_client() -> genai.Client:
    """Default client — text, vision, video, ADK-adjacent calls."""
    if use_vertexai():
        return _get_genai_client_cached(resolve_vertex_location(purpose="default"))
    return _get_genai_client_cached(_API_KEY_CLIENT_KEY)


@lru_cache(maxsize=1)
def get_image_genai_client() -> genai.Client:
    """Image-generation client — may target a different Vertex region to avoid 429."""
    if use_vertexai():
        location = resolve_vertex_location(purpose="image")
        default_location = resolve_vertex_location(purpose="default")
        if location != default_location:
            logger.info(
                "Image generation uses dedicated location %s (default: %s)",
                location,
                default_location,
            )
        return _get_genai_client_cached(location)
    return _get_genai_client_cached(_API_KEY_CLIENT_KEY)


def get_authenticated_genai_client() -> genai.Client:
    """Backward-compatible alias for get_genai_client()."""
    return get_genai_client()


def generate_text(
    prompt: str,
    *,
    model: str | None = None,
    config: types.GenerateContentConfig | None = None,
) -> str:
    """Generate text with the Gen AI SDK generate_content endpoint."""
    client = get_genai_client()
    response = client.models.generate_content(
        model=model or DEFAULT_TEXT_MODEL,
        contents=[types.Part.from_text(text=prompt)],
        config=config,
    )
    return (response.text or "").strip()


def generate_vision_from_gcs(
    image_gcs_uri: str,
    prompt: str,
    *,
    model: str | None = None,
    mime_type: str | None = None,
) -> str:
    """Analyze a GCS image with generate_content."""
    return generate_vision_from_gcs_multi([image_gcs_uri], prompt, model=model, mime_types=[mime_type] if mime_type else None)


def generate_vision_from_gcs_multi(
    image_gcs_uris: list[str],
    prompt: str,
    *,
    model: str | None = None,
    mime_types: list[str | None] | None = None,
) -> str:
    """Analyze one or more GCS images with generate_content."""
    if not image_gcs_uris:
        raise ValueError("At least one image GCS URI is required.")

    parts: list[types.Part] = []
    for index, uri in enumerate(image_gcs_uris):
        explicit_mime = mime_types[index] if mime_types and index < len(mime_types) else None
        resolved_mime = explicit_mime or (
            "image/png" if uri.endswith(".png") else "image/jpeg"
        )
        parts.append(types.Part.from_uri(file_uri=uri, mime_type=resolved_mime))
    parts.append(types.Part.from_text(text=prompt))

    client = get_genai_client()
    response = client.models.generate_content(
        model=model or DEFAULT_TEXT_MODEL,
        contents=parts,
    )
    return response.text or ""


def is_gemini_native_image_model(model_id: str) -> bool:
    """Gemini image models must use generate_content, not Imagen predict."""
    normalized = model_id.lower()
    return normalized.startswith("gemini") and "image" in normalized


def _image_gen_max_retries() -> int:
    return max(1, int(os.getenv("IMAGE_GEN_MAX_RETRIES", "3")))


def _image_gen_retry_delay_sec() -> float:
    return max(0.0, float(os.getenv("IMAGE_GEN_RETRY_DELAY_SEC", "5")))


def _generate_gemini_image_content(
    client: genai.Client,
    *,
    model: str,
    contents: str | list[typing.Any],
) -> typing.Any:
    """Call generate_content for Gemini image models with 429 backoff."""
    max_retries = _image_gen_max_retries()
    base_delay = _image_gen_retry_delay_sec()

    for attempt in range(1, max_retries + 1):
        try:
            return client.models.generate_content(
                model=model,
                contents=contents,
                config=types.GenerateContentConfig(response_modalities=["IMAGE"]),
            )
        except ClientError as exc:
            is_rate_limited = exc.code == 429
            if not is_rate_limited or attempt >= max_retries:
                raise
            delay = base_delay * attempt
            logger.warning(
                "Image generation rate limited (429), retry %s/%s in %.1fs",
                attempt,
                max_retries,
                delay,
            )
            time.sleep(delay)

    raise RuntimeError("Image generation failed after retries.")


def generate_image_from_prompt(
    *,
    prompt: str,
    model: str | None = None,
    aspect_ratio: str | None = None,
    output_gcs_uri: str | None = None,
    gcs_blob_path: str | None = None,
    reference_image_uris: list[str] | None = None,
    reference_mime_types: list[str | None] | None = None,
    client: genai.Client | None = None,
) -> dict[str, typing.Any]:
    """Generate one image via Gemini generate_content or Imagen generate_images."""
    resolved_model = model or os.getenv("IMAGEN_MODEL_ID", DEFAULT_IMAGE_MODEL)
    genai = client or get_image_genai_client()

    if is_gemini_native_image_model(resolved_model):
        effective_prompt = prompt
        if aspect_ratio:
            effective_prompt = f"{prompt}\n\nImage aspect ratio: {aspect_ratio}."

        contents: str | list[typing.Any] = effective_prompt
        if reference_image_uris:
            parts: list[typing.Any] = []
            for index, uri in enumerate(reference_image_uris):
                explicit_mime = (
                    reference_mime_types[index]
                    if reference_mime_types and index < len(reference_mime_types)
                    else None
                )
                resolved_mime = explicit_mime or (
                    "image/png" if uri.endswith(".png") else "image/jpeg"
                )
                parts.append(types.Part.from_uri(file_uri=uri, mime_type=resolved_mime))
            parts.append(types.Part.from_text(text=effective_prompt))
            contents = parts

        response = _generate_gemini_image_content(
            genai,
            model=resolved_model,
            contents=contents,
        )

        image_bytes: bytes | None = None
        mime_type = "image/png"
        parts = []
        if response.candidates and response.candidates[0].content:
            parts = response.candidates[0].content.parts or []
        for part in parts:
            if part.inline_data and part.inline_data.data:
                image_bytes = part.inline_data.data
                mime_type = part.inline_data.mime_type or mime_type
                break

        if not image_bytes:
            raise RuntimeError("No image generated from Gemini image model.")

        gcs_uri = None
        if output_gcs_uri:
            blob_path = gcs_blob_path or f"generated/{uuid.uuid4()}.png"
            gcs_uri = resolve_gcs_output_uri(output_gcs_uri, blob_path)
            bucket_name, blob = parse_gcs_uri(gcs_uri)
            upload_media_file_to_gcs(bucket_name, blob, image_bytes, mime_type)

        return {"bytes": image_bytes, "mime_type": mime_type, "gcs_uri": gcs_uri}

    config_kwargs: dict[str, typing.Any] = {"number_of_images": 1}
    if aspect_ratio:
        config_kwargs["aspect_ratio"] = aspect_ratio
    if output_gcs_uri:
        config_kwargs["output_gcs_uri"] = output_gcs_uri

    response = genai.models.generate_images(
        model=resolved_model,
        prompt=prompt,
        config=types.GenerateImagesConfig(**config_kwargs),
    )
    if not response.generated_images:
        raise RuntimeError("No images were generated. Check the prompt and model configuration.")

    image = response.generated_images[0].image
    gcs_uri = image.gcs_uri
    if not gcs_uri:
        raise ValueError("Missing GCS URI for generated image.")

    bucket_name, blob_path = parse_gcs_uri(gcs_uri)
    image_bytes, mime_type = download_media_file_from_gcs(bucket_name, blob_path)
    return {"bytes": image_bytes, "mime_type": mime_type, "gcs_uri": gcs_uri}


def wait_for_operation(
    operation: typing.Any,
    *,
    poll_seconds: int = 20,
    client: genai.Client | None = None,
) -> typing.Any:
    """Poll a long-running Gen AI operation until completion."""
    genai = client or get_genai_client()
    while not operation.done:
        time.sleep(poll_seconds)
        operation = genai.operations.get(operation)
        if operation.error:
            raise ClientError(f"Operation failed: {operation.error}")
    return operation


def generate_video_from_prompt(
    prompt: str,
    *,
    gcs_image_uri: str | None = None,
    image_mime_type: str = "image/png",
    model: str | None = None,
    output_gcs_uri: str | None = None,
    aspect_ratio: str = "16:9",
    duration_seconds: int = 8,
    client: genai.Client | None = None,
) -> types.Video:
    """Generate a video with the Gen AI SDK generate_videos endpoint."""
    bucket_uri = output_gcs_uri or os.getenv("MEDIA_FILES_BUCKET_GCS_URI")
    if not bucket_uri:
        raise ValueError("MEDIA_FILES_BUCKET_GCS_URI environment variable is not set.")

    resolved_model = model or os.getenv("VEO2_MODEL_ID", DEFAULT_VIDEO_MODEL)
    genai = client or get_genai_client()

    image_input = None
    if gcs_image_uri:
        image_input = types.Image(gcs_uri=gcs_image_uri, mime_type=image_mime_type)

    operation = genai.models.generate_videos(
        model=resolved_model,
        prompt=prompt,
        image=image_input,
        config=types.GenerateVideosConfig(
            number_of_videos=1,
            person_generation="allow_adult",
            aspect_ratio=aspect_ratio,
            duration_seconds=duration_seconds,
            output_gcs_uri=bucket_uri,
        ),
    )
    operation = wait_for_operation(operation, client=genai)

    response = operation.response
    if not response or not response.generated_videos:
        raise RuntimeError("No videos were generated.")

    return response.generated_videos[0].video
