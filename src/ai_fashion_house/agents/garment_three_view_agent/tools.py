import logging
import os
from io import BytesIO
from pathlib import Path

from PIL import Image

from ai_fashion_house.agents.garment_three_view_agent.prompts import get_image_prompt
from ai_fashion_house.utils.genai_client import generate_image_from_prompt
from ai_fashion_house.utils.gcp_utils import parse_gcs_uri, resolve_gcs_output_uri, upload_media_file_to_gcs

logger = logging.getLogger(__name__)

MAX_REFERENCE_IMAGES = 1
DEFAULT_ASPECT_RATIO = "16:9"
SUPPORTED_ASPECT_RATIOS = ("1:1", "3:4", "4:3", "9:16", "16:9")
RESULT_SECTION_NAME = "生成结果"


def upload_reference_images(
    images: list[tuple[bytes, str]],
    session_id: str,
) -> list[str]:
    """Upload user reference image(s) to GCS."""
    bucket_uri = os.getenv("MEDIA_FILES_BUCKET_GCS_URI")
    if not bucket_uri:
        raise ValueError("MEDIA_FILES_BUCKET_GCS_URI environment variable is not set.")
    if not images:
        raise ValueError("At least one reference image is required.")
    if len(images) > MAX_REFERENCE_IMAGES:
        raise ValueError(f"At most {MAX_REFERENCE_IMAGES} reference image(s) are supported.")

    uris: list[str] = []
    for index, (image_bytes, mime_type) in enumerate(images, start=1):
        ext = "png" if "png" in mime_type else "jpg"
        relative_path = f"garment_three_view/{session_id}/reference_{index}.{ext}"
        gcs_uri = resolve_gcs_output_uri(bucket_uri, relative_path)
        bucket_name, blob_path = parse_gcs_uri(gcs_uri)
        upload_media_file_to_gcs(bucket_name, blob_path, image_bytes, mime_type)
        uris.append(gcs_uri)
    return uris


def normalize_aspect_ratio(aspect_ratio: str | None) -> str:
    """Validate and normalize aspect ratio input."""
    if not aspect_ratio:
        return DEFAULT_ASPECT_RATIO
    normalized = aspect_ratio.strip()
    if normalized not in SUPPORTED_ASPECT_RATIOS:
        supported = ", ".join(SUPPORTED_ASPECT_RATIOS)
        raise ValueError(f"不支持的图片比例：{normalized}。可选：{supported}")
    return normalized


async def generate_three_view_images(
    session_id: str,
    reference_gcs_uris: list[str],
    reference_mime_types: list[str],
    aspect_ratio: str = DEFAULT_ASPECT_RATIO,
) -> list[dict[str, str]]:
    """Generate front view and composite three-view sheet from a reference image."""
    bucket_uri = os.getenv("MEDIA_FILES_BUCKET_GCS_URI")
    output_folder = Path(os.getenv("OUTPUT_FOLDER", "outputs"))
    output_folder.mkdir(parents=True, exist_ok=True)

    if not bucket_uri:
        raise ValueError("MEDIA_FILES_BUCKET_GCS_URI environment variable is not set.")

    resolved_ratio = normalize_aspect_ratio(aspect_ratio)
    results: list[dict[str, str]] = []

    front_spec = {
        "blob": "front_view.png",
        "filename": "garment_front_view.png",
        "caption": "正面",
    }
    front_prompt = get_image_prompt(1)
    front_generated = generate_image_from_prompt(
        prompt=front_prompt,
        aspect_ratio=resolved_ratio,
        output_gcs_uri=bucket_uri,
        gcs_blob_path=f"garment_three_view/{session_id}/{front_spec['blob']}",
        reference_image_uris=reference_gcs_uris,
        reference_mime_types=reference_mime_types,
    )
    front_gcs_uri = front_generated["gcs_uri"]
    if not front_gcs_uri:
        raise ValueError("Missing GCS URI for front view.")

    front_bytes = front_generated["bytes"]
    front_mime = front_generated["mime_type"]
    front_path = output_folder / front_spec["filename"]
    Image.open(BytesIO(front_bytes)).save(front_path)
    logger.info("Saved front view to %s", front_path)

    results.append({
        "filename": front_spec["filename"],
        "gcs_uri": front_gcs_uri,
        "mime_type": front_mime,
        "bytes": front_bytes,
        "section_name": RESULT_SECTION_NAME,
        "caption": front_spec["caption"],
        "sort_order": 1,
    })

    three_view_prompt = get_image_prompt(2)
    three_view_generated = generate_image_from_prompt(
        prompt=three_view_prompt,
        aspect_ratio=resolved_ratio,
        output_gcs_uri=bucket_uri,
        gcs_blob_path=f"garment_three_view/{session_id}/three_view_sheet.png",
        reference_image_uris=[*reference_gcs_uris, front_gcs_uri],
        reference_mime_types=[*reference_mime_types, front_mime],
    )
    three_view_gcs_uri = three_view_generated["gcs_uri"]
    if not three_view_gcs_uri:
        raise ValueError("Missing GCS URI for three-view sheet.")

    three_view_bytes = three_view_generated["bytes"]
    three_view_mime = three_view_generated["mime_type"]
    three_view_filename = "garment_three_view_sheet.png"
    three_view_path = output_folder / three_view_filename
    Image.open(BytesIO(three_view_bytes)).save(three_view_path)
    logger.info("Saved three-view sheet to %s", three_view_path)

    results.append({
        "filename": three_view_filename,
        "gcs_uri": three_view_gcs_uri,
        "mime_type": three_view_mime,
        "bytes": three_view_bytes,
        "section_name": RESULT_SECTION_NAME,
        "caption": "三视图",
        "sort_order": 2,
    })

    return results
