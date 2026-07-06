"""Tests for fal.ai media model registry and client helpers."""

from __future__ import annotations

import pytest

from ai_fashion_house.config.media_models import (
    get_image_model,
    get_video_model,
    media_models_catalog,
    resolve_image_endpoint,
    resolve_video_endpoint,
    validate_image_model_for_request,
)
from ai_fashion_house.utils.fal_client import (
    GeneratedVideo,
    _aspect_ratio_to_flux_image_size,
    _build_image_arguments,
    _build_video_arguments,
)


def test_default_image_model_is_flux_2_pro():
    catalog = media_models_catalog()
    assert catalog["default_image_model"] == "flux-2-pro"
    assert catalog["default_video_model"] == "seedance-2-fast"
    assert len(catalog["image_models"]) == 4
    assert len(catalog["video_models"]) == 6


def test_resolve_image_endpoint_t2i():
    spec, endpoint = resolve_image_endpoint("flux-2-pro", has_references=False)
    assert spec.key == "flux-2-pro"
    assert endpoint == "fal-ai/flux-2-pro"


def test_resolve_image_endpoint_i2i_nano_banana():
    spec, endpoint = resolve_image_endpoint("nano-banana-pro", has_references=True)
    assert spec.key == "nano-banana-pro"
    assert endpoint == "fal-ai/nano-banana-pro/edit"


def test_resolve_image_endpoint_kontext_requires_refs():
    with pytest.raises(ValueError, match="requires at least one reference"):
        validate_image_model_for_request("flux-kontext-pro", has_references=False)


def test_flux_2_pro_rejects_references():
    with pytest.raises(ValueError, match="does not support reference"):
        resolve_image_endpoint("flux-2-pro", has_references=True)


def test_resolve_video_i2v_and_t2v():
    spec, i2v = resolve_video_endpoint("seedance-2-fast", image_to_video=True)
    assert i2v.endswith("fast/image-to-video")
    _, t2v = resolve_video_endpoint("seedance-2-fast", image_to_video=False)
    assert t2v.endswith("fast/text-to-video")


def test_luma_has_no_t2v_fallback():
    with pytest.raises(ValueError, match="does not support text-to-video"):
        resolve_video_endpoint("luma-dream-machine", image_to_video=False)


def test_aspect_ratio_mapping():
    assert _aspect_ratio_to_flux_image_size("3:4") == "portrait_4_3"
    assert _aspect_ratio_to_flux_image_size("1:1") == "square_hd"


def test_build_flux_image_arguments():
    spec = get_image_model("flux-2-pro")
    args = _build_image_arguments(
        spec=spec,
        endpoint="fal-ai/flux-2-pro",
        prompt="runway dress",
        aspect_ratio="3:4",
        reference_urls=[],
        reference_part_labels=None,
    )
    assert args["image_size"] == "portrait_4_3"
    assert args["prompt"] == "runway dress"


def test_build_kontext_arguments_use_first_reference():
    spec = get_image_model("flux-kontext-max")
    args = _build_image_arguments(
        spec=spec,
        endpoint="fal-ai/flux-pro/kontext/max",
        prompt="edit garment",
        aspect_ratio="3:4",
        reference_urls=["https://example.com/a.png", "https://example.com/b.png"],
        reference_part_labels=None,
    )
    assert args["image_url"] == "https://example.com/a.png"


def test_build_kling_video_arguments():
    spec = get_video_model("kling-v3-pro")
    args = _build_video_arguments(
        spec=spec,
        endpoint="fal-ai/kling-video/v3/pro/image-to-video",
        prompt="model walking",
        image_url="https://example.com/frame.png",
        aspect_ratio="16:9",
        duration_seconds=8,
    )
    assert args["start_image_url"] == "https://example.com/frame.png"
    assert args["generate_audio"] is False
    assert args["duration"] == "8"


def test_generated_video_dataclass():
    video = GeneratedVideo(uri="gs://bucket/v.mp4", bytes=b"abc", mime_type="video/mp4")
    assert video.uri.endswith(".mp4")
