import asyncio
import logging
import os
from collections.abc import Awaitable, Callable
from io import BytesIO
from pathlib import Path
from typing import Optional

from google.genai.errors import ClientError
from PIL import Image

from ai_fashion_house.agents.fabric_weaver_agent.prompts import (
    get_editorial_grid_prompt,
    get_fabric_analysis_prompt,
    get_fabric_dna_prompt,
    get_garment_image_prompt,
    get_pattern_variation_grid_prompt,
    get_scene_video_prompt,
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

logger = logging.getLogger(__name__)

MAX_REFERENCE_IMAGES = 2
GARMENT_IMAGE_COUNT = 2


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
