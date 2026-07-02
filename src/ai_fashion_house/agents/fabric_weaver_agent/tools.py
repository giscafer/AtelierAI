import asyncio
import logging
import os
from collections.abc import Awaitable, Callable
from io import BytesIO
from pathlib import Path
from typing import Any, Optional

from google.genai.errors import ClientError
from PIL import Image

from ai_fashion_house.agents.fabric_weaver_agent.prompts import (
    get_editorial_grid_prompt,
    get_fabric_analysis_prompt,
    get_fabric_dna_prompt,
    get_garment_image_prompt,
    get_model_scene_analysis_prompt,
    get_pattern_variation_grid_prompt,
    get_scene_video_prompt,
    get_try_on_flat_garment_prompt,
)
from ai_fashion_house.utils.genai_client import (
    generate_image_from_prompt,
    generate_video_from_prompt,
    generate_vision_from_gcs_multi,
)
from ai_fashion_house.utils.gcp_utils import (
    download_media_file_from_gcs,
    parse_gcs_uri,
    resolve_gcs_output_uri,
    upload_media_file_to_gcs,
)
from ai_fashion_house.utils.replicate_client import run_idm_vton

logger = logging.getLogger(__name__)

MAX_REFERENCE_IMAGES = 2
GARMENT_IMAGE_COUNT = 2

def _extract_markdown_section(text: str, heading: str) -> str:
    """Return the body under `## {heading}` through the next `##` or end."""
    marker = f"## {heading}"
    if marker not in text:
        return text.strip()
    start = text.index(marker) + len(marker)
    remainder = text[start:].lstrip("\n")
    next_heading = remainder.find("\n## ")
    if next_heading == -1:
        return remainder.strip()
    return remainder[:next_heading].strip()


def _condense_try_on_analysis(model_analysis: str, fabric_analysis: str) -> tuple[str, str]:
    """Keep English spec sections for prompt helpers / tests."""
    model_spec = _extract_markdown_section(model_analysis, "Model Scene Spec")
    fabric_spec = _extract_markdown_section(fabric_analysis, "Fabric Fidelity Spec")
    if model_spec == model_analysis.strip():
        model_spec = model_analysis.strip()[:3000]
    if fabric_spec == fabric_analysis.strip():
        fabric_spec = fabric_analysis.strip()[:3000]
    return model_spec, fabric_spec


def _infer_idm_vton_category(model_analysis: str, extra_constraints: str) -> tuple[str, bool]:
    """Return IDM-VTON (category, force_dc) from scene analysis text."""
    blob = f"{model_analysis}\n{extra_constraints}".lower()
    dress_keys = (
        "dress",
        "gown",
        "wedding",
        "one-piece",
        "one_piece",
        "jumpsuit",
        "连衣裙",
        "婚纱",
        "礼裙",
        "连体",
    )
    lower_keys = (
        "pants",
        "trousers",
        "skirt",
        "jeans",
        "shorts",
        "半裙",
        "长裤",
        "裤",
        "下装",
    )
    if any(key in blob for key in dress_keys):
        return "dresses", True
    if any(key in blob for key in lower_keys):
        return "lower_body", False
    return "upper_body", False


def _build_idm_garment_description(model_analysis: str, extra_constraints: str) -> str:
    if extra_constraints.strip():
        return extra_constraints.strip()[:500]

    spec = _extract_markdown_section(model_analysis, "Model Scene Spec")
    for line in spec.splitlines():
        stripped = line.strip()
        if "primary_garment_type" in stripped.lower() and ":" in stripped:
            return stripped.split(":", 1)[1].strip().strip("`\"'")[:500]
    if spec.strip():
        return spec.strip().splitlines()[0][:500]
    return "fashion garment"


def _model_image_needs_crop(model_image_bytes: bytes) -> bool:
    with Image.open(BytesIO(model_image_bytes)) as img:
        width, height = img.size
    if height == 0:
        return False
    return abs((width / height) - 0.75) > 0.08



def _bytesio_for_replicate(image_bytes: bytes) -> BytesIO:
    """Replicate SDK accepts file-like objects and uploads them directly."""
    buffer = BytesIO(image_bytes)
    buffer.name = "input.png"  # type: ignore[attr-defined]
    return buffer


def upload_reference_images(
    images: list[tuple[bytes, str]],
    session_id: str,
) -> list[str]:
    """Upload up to two user reference images to GCS."""
    bucket_uri = os.getenv("MEDIA_FILES_BUCKET_GCS_URI")
    if not bucket_uri:
        raise ValueError("MEDIA_FILES_BUCKET_GCS_URI environment variable is not set.")
    if not images:
        raise ValueError("At least one reference image is required.")
    if len(images) > MAX_REFERENCE_IMAGES:
        raise ValueError(f"At most {MAX_REFERENCE_IMAGES} reference images are supported.")

    uris: list[str] = []
    for index, (image_bytes, mime_type) in enumerate(images, start=1):
        ext = "png" if "png" in mime_type else "jpg"
        relative_path = f"fabric_weaver/{session_id}/reference_{index}.{ext}"
        gcs_uri = resolve_gcs_output_uri(bucket_uri, relative_path)
        bucket_name, blob_path = parse_gcs_uri(gcs_uri)
        upload_media_file_to_gcs(bucket_name, blob_path, image_bytes, mime_type)
        uris.append(gcs_uri)
    return uris


def upload_try_on_images(
    model_image: tuple[bytes, str],
    fabric_image: tuple[bytes, str],
    session_id: str,
) -> tuple[str, str]:
    """Upload model and fabric reference images for try-on."""
    bucket_uri = os.getenv("MEDIA_FILES_BUCKET_GCS_URI")
    if not bucket_uri:
        raise ValueError("MEDIA_FILES_BUCKET_GCS_URI environment variable is not set.")

    model_bytes, model_mime = model_image
    fabric_bytes, fabric_mime = fabric_image
    model_ext = "png" if "png" in model_mime else "jpg"
    fabric_ext = "png" if "png" in fabric_mime else "jpg"

    model_path = f"fabric_weaver/{session_id}/model_reference.{model_ext}"
    fabric_path = f"fabric_weaver/{session_id}/fabric_reference.{fabric_ext}"

    model_uri = resolve_gcs_output_uri(bucket_uri, model_path)
    fabric_uri = resolve_gcs_output_uri(bucket_uri, fabric_path)

    model_bucket, model_blob = parse_gcs_uri(model_uri)
    fabric_bucket, fabric_blob = parse_gcs_uri(fabric_uri)
    upload_media_file_to_gcs(model_bucket, model_blob, model_bytes, model_mime)
    upload_media_file_to_gcs(fabric_bucket, fabric_blob, fabric_bytes, fabric_mime)
    return model_uri, fabric_uri


def analyze_model_scene(image_gcs_uri: str, mime_type: str) -> str:
    """Use Gemini vision to analyze the model photo for try-on."""
    return generate_vision_from_gcs_multi(
        [image_gcs_uri],
        get_model_scene_analysis_prompt(),
        mime_types=[mime_type],
    )


def analyze_fabric_reference(image_gcs_uris: list[str], mime_types: list[str]) -> str:
    """Use Gemini vision to analyze fabric reference image(s)."""
    return generate_vision_from_gcs_multi(
        image_gcs_uris,
        get_fabric_analysis_prompt(),
        mime_types=mime_types,
    )


def analyze_fabric_dna(image_gcs_uris: list[str], mime_types: list[str]) -> str:
    """Extract transferable Fabric DNA for pattern variation design."""
    return generate_vision_from_gcs_multi(
        image_gcs_uris,
        get_fabric_dna_prompt(),
        mime_types=mime_types,
    )


def _generate_single_garment_image(
    *,
    fabric_analysis: str,
    session_id: str,
    index: int,
    extra_constraints: str,
    use_grid: bool,
    recolor_fabric: bool,
    fabric_color: str,
    fabric_pantone: str,
    display_scene: str,
    bucket_uri: str,
    output_folder: Path,
    reference_gcs_uris: list[str] | None,
    reference_mime_types: list[str] | None,
) -> dict[str, str]:
    if use_grid:
        prompt = get_editorial_grid_prompt(
            fabric_analysis,
            extra_constraints,
            recolor_fabric=recolor_fabric,
            fabric_color=fabric_color,
            fabric_pantone=fabric_pantone,
            display_scene=display_scene,
        )
        aspect_ratio = "1:1"
    else:
        prompt = get_garment_image_prompt(
            fabric_analysis,
            index,
            extra_constraints,
            recolor_fabric=recolor_fabric,
            fabric_color=fabric_color,
            fabric_pantone=fabric_pantone,
            display_scene=display_scene,
        )
        aspect_ratio = "3:4"

    generated = generate_image_from_prompt(
        prompt=prompt,
        aspect_ratio=aspect_ratio,
        output_gcs_uri=bucket_uri,
        gcs_blob_path=f"fabric_weaver/{session_id}/garment_image_{index}.png",
        reference_image_uris=reference_gcs_uris,
        reference_mime_types=reference_mime_types,
    )
    gcs_uri = generated["gcs_uri"]
    if not gcs_uri:
        raise ValueError(f"Missing GCS URI for garment image {index}.")

    image_bytes = generated["bytes"]
    image_mime = generated["mime_type"]

    filename = f"garment_image_{index}.png"
    local_path = output_folder / filename
    Image.open(BytesIO(image_bytes)).save(local_path)
    logger.info("Saved garment image %s to %s", index, local_path)

    return {
        "filename": filename,
        "gcs_uri": gcs_uri,
        "mime_type": image_mime,
        "bytes": image_bytes,
        "is_grid": use_grid,
    }


async def generate_garment_images(
    fabric_analysis: str,
    session_id: str,
    extra_constraints: str = "",
    reference_gcs_uris: list[str] | None = None,
    reference_mime_types: list[str] | None = None,
    include_grid: bool = True,
    recolor_fabric: bool = False,
    fabric_color: str = "#C4A77D",
    fabric_pantone: str = "",
    display_scene: str = "runway",
    *,
    emit_log: Callable[[str, str], Awaitable[None]] | None = None,
) -> list[dict[str, str]]:
    """Generate editorial garment images based on fabric analysis."""
    bucket_uri = os.getenv("MEDIA_FILES_BUCKET_GCS_URI")
    output_folder = Path(os.getenv("OUTPUT_FOLDER", "outputs"))
    output_folder.mkdir(parents=True, exist_ok=True)

    if not bucket_uri:
        raise ValueError("MEDIA_FILES_BUCKET_GCS_URI environment variable is not set.")

    results: list[dict[str, str]] = []

    for i in range(1, GARMENT_IMAGE_COUNT + 1):
        use_grid = include_grid and i == 2
        label = "四宫格成衣图" if use_grid else f"成衣效果图 {i}"
        if emit_log:
            await emit_log(
                "generate",
                f"正在生成{label}（{i}/{GARMENT_IMAGE_COUNT}）…",
            )

        result = await asyncio.to_thread(
            _generate_single_garment_image,
            fabric_analysis=fabric_analysis,
            session_id=session_id,
            index=i,
            extra_constraints=extra_constraints,
            use_grid=use_grid,
            recolor_fabric=recolor_fabric,
            fabric_color=fabric_color,
            fabric_pantone=fabric_pantone,
            display_scene=display_scene,
            bucket_uri=bucket_uri,
            output_folder=output_folder,
            reference_gcs_uris=reference_gcs_uris,
            reference_mime_types=reference_mime_types,
        )
        results.append(result)

    return results


def generate_pattern_variation_grid(
    fabric_dna: str,
    session_id: str,
    *,
    design_direction: str = "",
    variation_strategy: str = "balanced",
    recolor_fabric: bool = False,
    fabric_color: str = "#C4A77D",
    fabric_pantone: str = "",
    reference_gcs_uris: list[str] | None = None,
    reference_mime_types: list[str] | None = None,
) -> dict[str, str]:
    """Generate a single 2x2 textile pattern variation board."""
    bucket_uri = os.getenv("MEDIA_FILES_BUCKET_GCS_URI")
    output_folder = Path(os.getenv("OUTPUT_FOLDER", "outputs"))
    output_folder.mkdir(parents=True, exist_ok=True)

    if not bucket_uri:
        raise ValueError("MEDIA_FILES_BUCKET_GCS_URI environment variable is not set.")

    prompt = get_pattern_variation_grid_prompt(
        fabric_dna,
        design_direction,
        variation_strategy=variation_strategy,
        recolor_fabric=recolor_fabric,
        fabric_color=fabric_color,
        fabric_pantone=fabric_pantone,
    )
    generated = generate_image_from_prompt(
        prompt=prompt,
        aspect_ratio="1:1",
        output_gcs_uri=bucket_uri,
        gcs_blob_path=f"fabric_weaver/{session_id}/pattern_variation_grid.png",
        reference_image_uris=reference_gcs_uris,
        reference_mime_types=reference_mime_types,
    )
    gcs_uri = generated["gcs_uri"]
    if not gcs_uri:
        raise ValueError("Missing GCS URI for pattern variation grid.")

    image_bytes = generated["bytes"]
    image_mime = generated["mime_type"]
    filename = "fabric_pattern_variation_grid.png"
    local_path = output_folder / filename
    Image.open(BytesIO(image_bytes)).save(local_path)
    logger.info("Saved pattern variation grid to %s", local_path)

    return {
        "filename": filename,
        "gcs_uri": gcs_uri,
        "mime_type": image_mime,
        "bytes": image_bytes,
        "is_grid": True,
    }


def _try_generate_video(prompt: str, gcs_image_uri: Optional[str] = None):
    return generate_video_from_prompt(
        prompt,
        gcs_image_uri=gcs_image_uri,
        image_mime_type="image/png",
    )


def _generate_scene_video_sync(image_gcs_uri: str, scene_description: str) -> dict:
    """Blocking video generation + GCS download (run in a thread)."""
    output_folder = Path(os.getenv("OUTPUT_FOLDER", "outputs"))
    output_folder.mkdir(parents=True, exist_ok=True)

    prompt = get_scene_video_prompt(scene_description)

    try:
        video = _try_generate_video(prompt, gcs_image_uri=image_gcs_uri)
    except ClientError as e:
        if e.code != 400:
            raise
        logger.warning("Image-to-video failed, retrying text-to-video: %s", e)
        video = _try_generate_video(prompt, gcs_image_uri=None)

    video_gcs_uri = video.uri
    if not video_gcs_uri:
        raise ValueError("Video GCS URI is missing.")

    bucket_name, blob_path = parse_gcs_uri(video_gcs_uri)
    video_bytes, video_mime = download_media_file_from_gcs(bucket_name, blob_path)

    filename = "fabric_weaver_video.mp4"
    local_path = output_folder / filename
    local_path.write_bytes(video_bytes)
    logger.info("Saved fabric weaver video to %s", local_path)

    return {
        "filename": filename,
        "gcs_uri": video_gcs_uri,
        "mime_type": video_mime,
        "bytes": video_bytes,
    }


async def generate_scene_video(image_gcs_uri: str, scene_description: str) -> dict:
    """Generate a cinematic video from selected garment image and scene description."""
    return await asyncio.to_thread(
        _generate_scene_video_sync, image_gcs_uri, scene_description
    )


def generate_try_on_flat_garment(
    fabric_analysis: str,
    session_id: str,
    extra_constraints: str,
    *,
    fabric_gcs_uri: str,
    fabric_mime: str,
    recolor_fabric: bool = False,
    fabric_color: str = "#C4A77D",
    fabric_pantone: str = "",
) -> dict[str, str]:
    """Generate an isolated flat garment image from fabric swatch (no model)."""
    bucket_uri = os.getenv("MEDIA_FILES_BUCKET_GCS_URI")
    output_folder = Path(os.getenv("OUTPUT_FOLDER", "outputs"))
    output_folder.mkdir(parents=True, exist_ok=True)
    if not bucket_uri:
        raise ValueError("MEDIA_FILES_BUCKET_GCS_URI environment variable is not set.")

    prompt = get_try_on_flat_garment_prompt(
        fabric_analysis,
        extra_constraints,
        recolor_fabric=recolor_fabric,
        fabric_color=fabric_color,
        fabric_pantone=fabric_pantone,
    )
    generated = generate_image_from_prompt(
        prompt=prompt,
        aspect_ratio="3:4",
        output_gcs_uri=bucket_uri,
        gcs_blob_path=f"fabric_weaver/{session_id}/try_on_garment_1.png",
        reference_image_uris=[fabric_gcs_uri],
        reference_mime_types=[fabric_mime],
    )
    gcs_uri = generated["gcs_uri"]
    if not gcs_uri:
        raise ValueError("Missing GCS URI for try-on flat garment.")

    image_bytes = generated["bytes"]
    image_mime = generated["mime_type"]
    filename = "try_on_garment_1.png"
    local_path = output_folder / filename
    Image.open(BytesIO(image_bytes)).save(local_path)
    logger.info("Saved try-on flat garment to %s", local_path)

    return {
        "filename": filename,
        "gcs_uri": gcs_uri,
        "mime_type": image_mime,
        "bytes": image_bytes,
        "is_grid": False,
    }


def generate_try_on_idm_vton(
    session_id: str,
    *,
    category: str,
    garment_description: str,
    model_image_bytes: bytes,
    garment_image_bytes: bytes,
) -> dict[str, str]:
    """Virtual try-on via external inference service."""
    bucket_uri = os.getenv("MEDIA_FILES_BUCKET_GCS_URI")
    output_folder = Path(os.getenv("OUTPUT_FOLDER", "outputs"))
    output_folder.mkdir(parents=True, exist_ok=True)

    if not bucket_uri:
        raise ValueError("MEDIA_FILES_BUCKET_GCS_URI environment variable is not set.")

    if category not in {"upper_body", "lower_body", "dresses"}:
        raise ValueError(f"Unsupported try-on category: {category}")

    force_dc = category == "dresses"
    crop = _model_image_needs_crop(model_image_bytes)
    steps_raw = os.getenv("REPLICATE_IDM_VTON_STEPS", "30").strip()
    steps = int(steps_raw) if steps_raw.isdigit() else 30
    seed_raw = os.getenv("REPLICATE_IDM_VTON_SEED", "42").strip()
    seed = int(seed_raw) if seed_raw.isdigit() else 42
    garment_des = garment_description.strip()[:500] or "fashion garment"

    image_bytes, image_mime = run_idm_vton(
        human_image=_bytesio_for_replicate(model_image_bytes),
        garment_image=_bytesio_for_replicate(garment_image_bytes),
        garment_description=garment_des,
        category=category,
        crop=crop,
        force_dc=force_dc,
        steps=steps,
        seed=seed,
    )

    filename = "try_on_image_1.png"
    relative_path = f"fabric_weaver/{session_id}/{filename}"
    gcs_uri = resolve_gcs_output_uri(bucket_uri, relative_path)
    bucket_name, blob_path = parse_gcs_uri(gcs_uri)
    upload_media_file_to_gcs(bucket_name, blob_path, image_bytes, image_mime)

    local_path = output_folder / filename
    Image.open(BytesIO(image_bytes)).save(local_path)
    logger.info(
        "Saved try-on result to %s (category=%s crop=%s)",
        local_path,
        category,
        crop,
    )

    return {
        "filename": filename,
        "gcs_uri": gcs_uri,
        "mime_type": image_mime,
        "bytes": image_bytes,
        "is_grid": False,
    }
