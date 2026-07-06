"""Registry of fal.ai image and video models for UI selection and backend routing."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ImageModelSpec:
    key: str
    label_zh: str
    label_en: str
    endpoint_t2i: str | None
    endpoint_i2i: str | None
    requires_reference: bool
    supports_multi_reference: bool
    default_aspect_ratios: tuple[str, ...]
    description_zh: str = ""
    description_en: str = ""


@dataclass(frozen=True)
class VideoModelSpec:
    key: str
    label_zh: str
    label_en: str
    endpoint_i2v: str
    endpoint_t2v: str | None
    default_duration: int
    default_aspect_ratio: str
    supports_audio: bool
    description_zh: str = ""
    description_en: str = ""


IMAGE_MODELS: tuple[ImageModelSpec, ...] = (
    ImageModelSpec(
        key="flux-2-pro",
        label_zh="Flux 2 Pro",
        label_en="Flux 2 Pro",
        endpoint_t2i="fal-ai/flux-2-pro",
        endpoint_i2i=None,
        requires_reference=False,
        supports_multi_reference=False,
        default_aspect_ratios=("1:1", "3:4", "16:9"),
        description_zh="高质量服装渲染，写实上身效果",
        description_en="High-quality garment rendering with photorealistic fit",
    ),
    ImageModelSpec(
        key="flux-kontext-pro",
        label_zh="Flux Kontext Pro",
        label_en="Flux Kontext Pro",
        endpoint_t2i=None,
        endpoint_i2i="fal-ai/flux-pro/kontext",
        requires_reference=True,
        supports_multi_reference=False,
        default_aspect_ratios=("1:1", "3:4", "16:9"),
        description_zh="参考图编辑/改款，上下文理解强",
        description_en="Reference-based editing with strong context understanding",
    ),
    ImageModelSpec(
        key="flux-kontext-max",
        label_zh="Flux Kontext Max",
        label_en="Flux Kontext Max",
        endpoint_t2i=None,
        endpoint_i2i="fal-ai/flux-pro/kontext/max",
        requires_reference=True,
        supports_multi_reference=False,
        default_aspect_ratios=("1:1", "3:4", "16:9"),
        description_zh="最高质量参考图编辑，细节与一致性最佳",
        description_en="Highest-quality reference editing and consistency",
    ),
    ImageModelSpec(
        key="nano-banana-pro",
        label_zh="Nano Banana Pro",
        label_en="Nano Banana Pro",
        endpoint_t2i="fal-ai/nano-banana-pro",
        endpoint_i2i="fal-ai/nano-banana-pro/edit",
        requires_reference=False,
        supports_multi_reference=True,
        default_aspect_ratios=("1:1", "3:4", "16:9"),
        description_zh="支持多参考图，文字渲染与纹样保真",
        description_en="Multi-reference editing with strong typography",
    ),
)

VIDEO_MODELS: tuple[VideoModelSpec, ...] = (
    VideoModelSpec(
        key="seedance-2-fast",
        label_zh="Seedance 2.0 Fast",
        label_en="Seedance 2.0 Fast",
        endpoint_i2v="fal-ai/bytedance/seedance-2.0/fast/image-to-video",
        endpoint_t2v="fal-ai/bytedance/seedance-2.0/fast/text-to-video",
        default_duration=8,
        default_aspect_ratio="16:9",
        supports_audio=False,
        description_zh="快速、高性价比走秀视频",
        description_en="Fast, cost-effective runway motion video",
    ),
    VideoModelSpec(
        key="kling-v3-pro",
        label_zh="Kling 3 Pro",
        label_en="Kling 3 Pro",
        endpoint_i2v="fal-ai/kling-video/v3/pro/image-to-video",
        endpoint_t2v="fal-ai/kling-video/v3/pro/text-to-video",
        default_duration=8,
        default_aspect_ratio="16:9",
        supports_audio=False,
        description_zh="电影级画面与流畅运动",
        description_en="Cinematic visuals with fluid motion",
    ),
    VideoModelSpec(
        key="kling-v3-standard",
        label_zh="Kling 3 Standard",
        label_en="Kling 3 Standard",
        endpoint_i2v="fal-ai/kling-video/v3/standard/image-to-video",
        endpoint_t2v="fal-ai/kling-video/v3/standard/text-to-video",
        default_duration=8,
        default_aspect_ratio="16:9",
        supports_audio=False,
        description_zh="Kling 3 标准档，平衡质量与成本",
        description_en="Kling 3 standard tier balancing quality and cost",
    ),
    VideoModelSpec(
        key="kling-2.1-pro",
        label_zh="Kling 2.1 Pro",
        label_en="Kling 2.1 Pro",
        endpoint_i2v="fal-ai/kling-video/v2.1/pro/image-to-video",
        endpoint_t2v="fal-ai/kling-video/v2.1/master/text-to-video",
        default_duration=8,
        default_aspect_ratio="16:9",
        supports_audio=False,
        description_zh="成熟稳定的 Kling 2.1 专业版",
        description_en="Mature and stable Kling 2.1 Pro",
    ),
    VideoModelSpec(
        key="luma-dream-machine",
        label_zh="Luma Dream Machine",
        label_en="Luma Dream Machine",
        endpoint_i2v="fal-ai/luma-dream-machine/image-to-video",
        endpoint_t2v=None,
        default_duration=5,
        default_aspect_ratio="16:9",
        supports_audio=False,
        description_zh="Luma v1.5 图生视频",
        description_en="Luma Dream Machine v1.5 image-to-video",
    ),
    VideoModelSpec(
        key="luma-ray-2",
        label_zh="Luma Ray 2",
        label_en="Luma Ray 2",
        endpoint_i2v="fal-ai/luma-dream-machine/ray-2/image-to-video",
        endpoint_t2v=None,
        default_duration=5,
        default_aspect_ratio="16:9",
        supports_audio=False,
        description_zh="Luma Ray 2，运动更自然",
        description_en="Luma Ray 2 with more natural motion",
    ),
)

_IMAGE_BY_KEY = {spec.key: spec for spec in IMAGE_MODELS}
_VIDEO_BY_KEY = {spec.key: spec for spec in VIDEO_MODELS}


def default_image_model_key() -> str:
    return os.getenv("DEFAULT_IMAGE_MODEL", "flux-2-pro").strip() or "flux-2-pro"


def default_video_model_key() -> str:
    return os.getenv("DEFAULT_VIDEO_MODEL", "seedance-2-fast").strip() or "seedance-2-fast"


def get_image_model(key: str | None) -> ImageModelSpec:
    resolved = (key or default_image_model_key()).strip()
    spec = _IMAGE_BY_KEY.get(resolved)
    if spec is None:
        raise ValueError(f"Unknown image model: {resolved}")
    return spec


def get_video_model(key: str | None) -> VideoModelSpec:
    resolved = (key or default_video_model_key()).strip()
    spec = _VIDEO_BY_KEY.get(resolved)
    if spec is None:
        raise ValueError(f"Unknown video model: {resolved}")
    return spec


def resolve_image_endpoint(key: str | None, *, has_references: bool) -> tuple[ImageModelSpec, str]:
    spec = get_image_model(key)
    if has_references:
        if spec.endpoint_i2i:
            return spec, spec.endpoint_i2i
        if spec.requires_reference:
            raise ValueError(
                f"Image model '{spec.key}' requires reference images but has no edit endpoint."
            )
        raise ValueError(
            f"Image model '{spec.key}' does not support reference images. "
            "Choose nano-banana-pro or a Flux Kontext model."
        )
    if spec.requires_reference:
        raise ValueError(
            f"Image model '{spec.key}' requires at least one reference image."
        )
    if not spec.endpoint_t2i:
        raise ValueError(
            f"Image model '{spec.key}' only supports reference-based editing."
        )
    return spec, spec.endpoint_t2i


def resolve_video_endpoint(
    key: str | None,
    *,
    image_to_video: bool,
) -> tuple[VideoModelSpec, str]:
    spec = get_video_model(key)
    if image_to_video:
        return spec, spec.endpoint_i2v
    if spec.endpoint_t2v:
        return spec, spec.endpoint_t2v
    raise ValueError(
        f"Video model '{spec.key}' does not support text-to-video fallback."
    )


def validate_image_model_for_request(
    key: str | None,
    *,
    has_references: bool,
) -> ImageModelSpec:
    spec = get_image_model(key)
    if has_references and spec.requires_reference is False and spec.endpoint_i2i is None:
        raise ValueError(
            f"Image model '{spec.key}' does not support reference images."
        )
    if not has_references and spec.requires_reference:
        raise ValueError(
            f"Image model '{spec.key}' requires at least one reference image."
        )
    return spec


def list_image_models() -> list[ImageModelSpec]:
    return list(IMAGE_MODELS)


def list_video_models() -> list[VideoModelSpec]:
    return list(VIDEO_MODELS)


def image_model_to_dict(spec: ImageModelSpec) -> dict[str, Any]:
    return {
        "key": spec.key,
        "label_zh": spec.label_zh,
        "label_en": spec.label_en,
        "requires_reference": spec.requires_reference,
        "supports_multi_reference": spec.supports_multi_reference,
        "supports_t2i": spec.endpoint_t2i is not None,
        "supports_i2i": spec.endpoint_i2i is not None,
        "default_aspect_ratios": list(spec.default_aspect_ratios),
        "description_zh": spec.description_zh,
        "description_en": spec.description_en,
    }


def video_model_to_dict(spec: VideoModelSpec) -> dict[str, Any]:
    return {
        "key": spec.key,
        "label_zh": spec.label_zh,
        "label_en": spec.label_en,
        "default_duration": spec.default_duration,
        "default_aspect_ratio": spec.default_aspect_ratio,
        "supports_audio": spec.supports_audio,
        "supports_t2v_fallback": spec.endpoint_t2v is not None,
        "description_zh": spec.description_zh,
        "description_en": spec.description_en,
    }


def media_models_catalog() -> dict[str, Any]:
    return {
        "default_image_model": default_image_model_key(),
        "default_video_model": default_video_model_key(),
        "image_models": [image_model_to_dict(spec) for spec in IMAGE_MODELS],
        "video_models": [video_model_to_dict(spec) for spec in VIDEO_MODELS],
    }
