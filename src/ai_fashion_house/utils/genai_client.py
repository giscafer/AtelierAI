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


def use_vertexai() -> bool:
    return os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "").strip().lower() == "1"


@lru_cache(maxsize=1)
def get_genai_client() -> genai.Client:
    """Return a cached Google Gen AI SDK client (Vertex AI or Gemini API)."""
    if use_vertexai():
        project_id = os.getenv("GOOGLE_CLOUD_PROJECT")
        location = os.getenv("GOOGLE_CLOUD_LOCATION")
        if not project_id or not location:
            raise EnvironmentError(
                "GOOGLE_CLOUD_PROJECT and GOOGLE_CLOUD_LOCATION must be set for Vertex AI usage."
            )
        return genai.Client(vertexai=True, project=project_id, location=location)

    api_key = os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise EnvironmentError("GOOGLE_API_KEY must be set when not using Vertex AI.")
    return genai.Client(api_key=api_key)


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
    resolved_mime = mime_type or (
        "image/png" if image_gcs_uri.endswith(".png") else "image/jpeg"
    )
    client = get_genai_client()
    response = client.models.generate_content(
        model=model or DEFAULT_TEXT_MODEL,
        contents=[
            types.Part.from_uri(file_uri=image_gcs_uri, mime_type=resolved_mime),
            types.Part.from_text(text=prompt),
        ],
    )
    return response.text or ""


def is_gemini_native_image_model(model_id: str) -> bool:
    """Gemini image models must use generate_content, not Imagen predict."""
    normalized = model_id.lower()
    return normalized.startswith("gemini") and "image" in normalized


def generate_image_from_prompt(
    *,
    prompt: str,
    model: str | None = None,
    aspect_ratio: str | None = None,
    output_gcs_uri: str | None = None,
    gcs_blob_path: str | None = None,
    client: genai.Client | None = None,
) -> dict[str, typing.Any]:
    """Generate one image via Gemini generate_content or Imagen generate_images."""
    resolved_model = model or os.getenv("IMAGEN_MODEL_ID", DEFAULT_IMAGE_MODEL)
    genai = client or get_genai_client()

    if is_gemini_native_image_model(resolved_model):
        effective_prompt = prompt
        if aspect_ratio:
            effective_prompt = f"{prompt}\n\nImage aspect ratio: {aspect_ratio}."

        response = genai.models.generate_content(
            model=resolved_model,
            contents=effective_prompt,
            config=types.GenerateContentConfig(response_modalities=["IMAGE"]),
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
