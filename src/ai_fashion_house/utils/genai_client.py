"""Unified Google Gen AI SDK client for text and vision (image/video via fal_client)."""

from __future__ import annotations

import logging
import os
from functools import lru_cache

from dotenv import find_dotenv, load_dotenv
from google import genai
from google.genai import types

load_dotenv(find_dotenv())

logger = logging.getLogger(__name__)

DEFAULT_TEXT_MODEL = "gemini-2.5-flash"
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
    """Default client — text, vision, ADK-adjacent calls."""
    if use_vertexai():
        return _get_genai_client_cached(resolve_vertex_location(purpose="default"))
    return _get_genai_client_cached(_API_KEY_CLIENT_KEY)


@lru_cache(maxsize=1)
def get_image_genai_client() -> genai.Client:
    """Backward-compatible alias; fal.ai handles image generation now."""
    return get_genai_client()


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
