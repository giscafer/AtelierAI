"""Replicate API client — virtual try-on backend."""

from __future__ import annotations

import logging
import os
from io import BytesIO
from typing import Any

import httpx
from replicate.client import Client

logger = logging.getLogger(__name__)

DEFAULT_IDM_VTON_MODEL = (
    "cuuupid/idm-vton:0513734a452173b8173e907e3a59d19a36266e55b48528559432bd21c7d7e985"
)

IDM_VTON_CATEGORIES = frozenset({"upper_body", "lower_body", "dresses"})

DEFAULT_REPLICATE_HTTP_TIMEOUT_SECONDS = 600.0

TryOnImageInput = str | BytesIO

_replicate_client: Client | None = None


def get_idm_vton_model_id() -> str:
    return os.getenv("REPLICATE_IDM_VTON_MODEL", DEFAULT_IDM_VTON_MODEL).strip()


def _replicate_http_timeout_seconds() -> float:
    raw = os.getenv(
        "REPLICATE_HTTP_TIMEOUT_SECONDS",
        str(DEFAULT_REPLICATE_HTTP_TIMEOUT_SECONDS),
    ).strip()
    try:
        return max(60.0, float(raw))
    except ValueError:
        logger.warning(
            "Invalid REPLICATE_HTTP_TIMEOUT_SECONDS=%r, using default %s",
            raw,
            DEFAULT_REPLICATE_HTTP_TIMEOUT_SECONDS,
        )
        return DEFAULT_REPLICATE_HTTP_TIMEOUT_SECONDS


def _get_replicate_client() -> Client:
    """Replicate client with extended read timeout (IDM-VTON often exceeds 60s)."""
    global _replicate_client
    token = _require_api_token()
    timeout_sec = _replicate_http_timeout_seconds()
    if _replicate_client is None:
        _replicate_client = Client(
            api_token=token,
            timeout=httpx.Timeout(
                10.0,
                read=timeout_sec,
                write=timeout_sec,
                connect=10.0,
                pool=30.0,
            ),
        )
    return _replicate_client


def _require_api_token() -> str:
    token = os.getenv("REPLICATE_API_TOKEN", "").strip()
    if not token:
        raise ValueError("换装服务尚未配置，请联系管理员。")
    return token


def _read_output_bytes(output: Any) -> tuple[bytes, str]:
    if output is None:
        raise RuntimeError("换装服务未返回结果，请稍后重试。")

    if hasattr(output, "read"):
        data = output.read()
        mime = getattr(output, "content_type", None) or "image/jpeg"
        return data, mime.split(";")[0]

    url = str(getattr(output, "url", output))
    timeout = _replicate_http_timeout_seconds()
    with httpx.Client(follow_redirects=True, timeout=timeout) as client:
        response = client.get(url)
        response.raise_for_status()
        mime = response.headers.get("content-type", "image/jpeg").split(";")[0]
        return response.content, mime


def run_idm_vton(
    *,
    human_image: TryOnImageInput,
    garment_image: TryOnImageInput,
    garment_description: str,
    category: str = "upper_body",
    crop: bool = False,
    force_dc: bool = False,
    steps: int = 30,
    seed: int = 42,
) -> tuple[bytes, str]:
    """Run virtual try-on model on Replicate; returns output image bytes and MIME type."""
    if category not in IDM_VTON_CATEGORIES:
        raise ValueError(f"Unsupported try-on category: {category}")

    client = _get_replicate_client()
    payload = {
        "human_img": human_image,
        "garm_img": garment_image,
        "garment_des": garment_description,
        "category": category,
        "crop": crop,
        "force_dc": force_dc,
        "steps": max(1, min(steps, 40)),
        "seed": seed,
    }
    logger.info(
        "Virtual try-on category=%s crop=%s force_dc=%s steps=%s",
        category,
        crop,
        force_dc,
        payload["steps"],
    )
    # Prefer: wait caps at ~60s; IDM-VTON with 30 steps often needs 1–3 minutes.
    output = client.run(get_idm_vton_model_id(), input=payload, wait=False)
    return _read_output_bytes(output)
