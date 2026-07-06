import asyncio
import logging
import os
from collections.abc import Awaitable, Callable
from io import BytesIO
from pathlib import Path
from typing import Any, Optional

from PIL import Image

from ai_fashion_house.agents.fabric_weaver_agent.prompts import (
    get_editorial_grid_prompt,
    get_fabric_analysis_prompt,
    get_fabric_dna_prompt,
    get_garment_image_prompt,
    get_model_scene_analysis_prompt,
    get_pattern_variation_image_prompt,
    get_pattern_variation_plan_prompt,
    get_pattern_edit_spec_compile_prompt,
    parse_pattern_variation_plan,
    should_attach_pattern_reference,
    get_scene_video_prompt,
    get_try_on_flat_garment_prompt,
)
from ai_fashion_house.utils.fal_client import (
    generate_image_from_prompt,
    generate_video_with_fallback,
)
from ai_fashion_house.utils.genai_client import (
    generate_text,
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
MAX_PATTERN_REFERENCE_IMAGES = 1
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


def analyze_fabric_dna(
    image_gcs_uris: list[str],
    mime_types: list[str],
    *,
    design_direction: str = "",
) -> str:
    """Extract transferable Fabric DNA for pattern variation design."""
    return generate_vision_from_gcs_multi(
        image_gcs_uris,
        get_fabric_dna_prompt(design_direction),
        mime_types=mime_types,
    )


PATTERN_VARIATION_REFERENCE_LABEL = (
    "REFERENCE IMAGE — MATERIAL DNA ONLY: Use this image ONLY for material construction, "
    "thread weight hierarchy, openwork density range, transparency, and craft finish. "
    "Do NOT copy its motif identity, flower shapes, repeat layout, or pattern arrangement."
)

PATTERN_SURGICAL_EDIT_REFERENCE_LABEL = (
    "REFERENCE — SURGICAL EDIT SOURCE: Edit this fabric swatch in-place per the EDIT SPEC in the prompt. "
    "Keep Layer 1 LOCK (ground mesh/weave/color) and Layer 3 PRESERVE (vines, leaves, fillers, layout rhythm) "
    "aligned with this image. Replace ONLY Layer 2 REPLACE main motifs. "
    "Output must NOT be pixel-identical to the reference main flowers."
)


def format_pattern_variation_reference_label(
    design_direction: str = "",
    *,
    surgical_edit: bool = False,
) -> str:
    if surgical_edit:
        return PATTERN_SURGICAL_EDIT_REFERENCE_LABEL
    direction = design_direction.strip()
    if not direction:
        return PATTERN_VARIATION_REFERENCE_LABEL
    return (
        f"{PATTERN_VARIATION_REFERENCE_LABEL} "
        f"User design direction (MUST implement in output): {direction}"
    )


def compile_pattern_edit_spec(
    image_gcs_uris: list[str],
    mime_types: list[str],
    *,
    design_direction: str,
    fabric_dna: str,
) -> str:
    """Compile layered surgical edit spec from reference image + user direction."""
    return generate_vision_from_gcs_multi(
        image_gcs_uris,
        get_pattern_edit_spec_compile_prompt(design_direction, fabric_dna),
        mime_types=mime_types,
    )


def pattern_variation_output_count(*, recolor_fabric: bool) -> int:
    _ = recolor_fabric
    return 1


def plan_pattern_variations(
    fabric_dna: str,
    *,
    design_direction: str,
    variant_count: int = 2,
    edit_spec: str = "",
) -> tuple[str, list[str]]:
    """Plan variant directions before image generation."""
    prompt = get_pattern_variation_plan_prompt(
        fabric_dna,
        design_direction,
        variant_count=variant_count,
        edit_spec=edit_spec,
    )
    plan_text = generate_text(prompt)
    variant_briefs = parse_pattern_variation_plan(
        plan_text,
        variant_count=variant_count,
        design_direction=design_direction,
    )
    return plan_text, variant_briefs


def _generate_single_pattern_variation_image(
    *,
    fabric_dna: str,
    session_id: str,
    index: int,
    design_direction: str,
    variant_brief: str,
    total_variants: int,
    recolor_fabric: bool,
    fabric_color: str,
    fabric_pantone: str,
    bucket_uri: str,
    output_folder: Path,
    reference_gcs_uris: list[str] | None,
    reference_mime_types: list[str] | None,
    edit_spec: str = "",
    image_model: str | None = None,
) -> dict[str, str]:
    attach_reference = should_attach_pattern_reference(
        recolor_fabric=recolor_fabric,
        design_direction=design_direction,
    )
    surgical_edit = bool(edit_spec.strip()) and bool(design_direction.strip())
    prompt = get_pattern_variation_image_prompt(
        fabric_dna,
        design_direction,
        variant_brief=variant_brief,
        variant_index=index,
        total_variants=total_variants,
        recolor_fabric=recolor_fabric,
        fabric_color=fabric_color,
        fabric_pantone=fabric_pantone,
        attach_reference=attach_reference,
        edit_spec=edit_spec,
    )
    reference_labels = None
    effective_reference_uris = reference_gcs_uris if attach_reference else None
    effective_reference_mimes = reference_mime_types if attach_reference else None
    logger.info(
        "Pattern variation image %s: attach_reference=%s surgical_edit=%s",
        index,
        attach_reference,
        surgical_edit,
    )
    if effective_reference_uris:
        label = format_pattern_variation_reference_label(
            design_direction,
            surgical_edit=surgical_edit,
        )
        reference_labels = [label] * len(effective_reference_uris)
    generated = generate_image_from_prompt(
        prompt=prompt,
        model_key=image_model,
        aspect_ratio="1:1",
        output_gcs_uri=bucket_uri,
        gcs_blob_path=f"fabric_weaver/{session_id}/fabric_pattern_variation_{index}.png",
        reference_image_uris=effective_reference_uris,
        reference_mime_types=effective_reference_mimes,
        reference_part_labels=reference_labels,
    )
    gcs_uri = generated["gcs_uri"]
    if not gcs_uri:
        raise ValueError(f"Missing GCS URI for pattern variation image {index}.")

    image_bytes = generated["bytes"]
    image_mime = generated["mime_type"]
    filename = f"fabric_pattern_variation_{index}.png"
    local_path = output_folder / filename
    Image.open(BytesIO(image_bytes)).save(local_path)
    logger.info("Saved pattern variation image %s to %s", index, local_path)

    return {
        "filename": filename,
        "gcs_uri": gcs_uri,
        "mime_type": image_mime,
        "bytes": image_bytes,
        "is_grid": False,
    }


def generate_pattern_variation_images(
    fabric_dna: str,
    session_id: str,
    *,
    design_direction: str = "",
    variant_briefs: list[str] | None = None,
    recolor_fabric: bool = False,
    fabric_color: str = "#C4A77D",
    fabric_pantone: str = "",
    reference_gcs_uris: list[str] | None = None,
    reference_mime_types: list[str] | None = None,
    edit_spec: str = "",
    image_model: str | None = None,
) -> list[dict[str, str]]:
    """Generate one textile pattern variation image."""
    bucket_uri = os.getenv("MEDIA_FILES_BUCKET_GCS_URI")
    output_folder = Path(os.getenv("OUTPUT_FOLDER", "outputs"))
    output_folder.mkdir(parents=True, exist_ok=True)

    if not bucket_uri:
        raise ValueError("MEDIA_FILES_BUCKET_GCS_URI environment variable is not set.")

    total = pattern_variation_output_count(recolor_fabric=recolor_fabric)
    briefs = variant_briefs or [""] * total
    results: list[dict[str, str]] = []

    for index in range(1, total + 1):
        result = _generate_single_pattern_variation_image(
            fabric_dna=fabric_dna,
            session_id=session_id,
            index=index,
            design_direction=design_direction,
            variant_brief=briefs[index - 1] if index - 1 < len(briefs) else "",
            total_variants=total,
            recolor_fabric=recolor_fabric,
            fabric_color=fabric_color,
            fabric_pantone=fabric_pantone,
            bucket_uri=bucket_uri,
            output_folder=output_folder,
            reference_gcs_uris=reference_gcs_uris,
            reference_mime_types=reference_mime_types,
            edit_spec=edit_spec,
            image_model=image_model,
        )
        results.append(result)

    return results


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
    image_model: str | None = None,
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
        model_key=image_model,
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
    image_model: str | None = None,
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
            image_model=image_model,
        )
        results.append(result)

    return results


def _try_generate_video(
    prompt: str,
    gcs_image_uri: Optional[str] = None,
    *,
    video_model: str | None = None,
):
    return generate_video_with_fallback(
        prompt,
        gcs_image_uri=gcs_image_uri,
        model_key=video_model,
    )


def _generate_scene_video_sync(
    image_gcs_uri: str,
    scene_description: str,
    *,
    video_model: str | None = None,
) -> dict:
    """Blocking video generation + GCS download (run in a thread)."""
    output_folder = Path(os.getenv("OUTPUT_FOLDER", "outputs"))
    output_folder.mkdir(parents=True, exist_ok=True)

    prompt = get_scene_video_prompt(scene_description)
    video = _try_generate_video(prompt, gcs_image_uri=image_gcs_uri, video_model=video_model)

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


async def generate_scene_video(
    image_gcs_uri: str,
    scene_description: str,
    *,
    video_model: str | None = None,
) -> dict:
    """Generate a cinematic video from selected garment image and scene description."""
    return await asyncio.to_thread(
        _generate_scene_video_sync,
        image_gcs_uri,
        scene_description,
        video_model=video_model,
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
    image_model: str | None = None,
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
        model_key=image_model,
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
