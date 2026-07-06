import logging
import os
from io import BytesIO
from pathlib import Path

from PIL import Image

from ai_fashion_house.agents.garment_cad_agent.prompts import (
    DEFAULT_NEGATIVE_PROMPT,
    get_garment_cad_iteration_prompt,
    get_garment_cad_prompt,
    parse_cad_prompt_response,
)
from ai_fashion_house.utils.fal_client import generate_image_from_prompt
from ai_fashion_house.utils.genai_client import generate_text
from ai_fashion_house.utils.gcp_utils import parse_gcs_uri, resolve_gcs_output_uri, upload_media_file_to_gcs

logger = logging.getLogger(__name__)

MAX_CAD_REFERENCE_IMAGES = 1
CAD_REFERENCE_LABEL = (
    "Optional reference image for garment CAD technical flat sketch. "
    "Use structure and proportions as guidance only; output must remain 2D CAD line art."
)


def upload_reference_images(
    images: list[tuple[bytes, str]],
    session_id: str,
) -> list[str]:
    """Upload optional reference image(s) to GCS under garment_cad/."""
    bucket_uri = os.getenv("MEDIA_FILES_BUCKET_GCS_URI")
    if not bucket_uri:
        raise ValueError("MEDIA_FILES_BUCKET_GCS_URI environment variable is not set.")
    if len(images) > MAX_CAD_REFERENCE_IMAGES:
        raise ValueError(f"服装美工图最多支持 {MAX_CAD_REFERENCE_IMAGES} 张参考图。")

    uris: list[str] = []
    for index, (image_bytes, mime_type) in enumerate(images, start=1):
        ext = "png" if "png" in mime_type else "jpg"
        relative_path = f"garment_cad/{session_id}/reference_{index}.{ext}"
        gcs_uri = resolve_gcs_output_uri(bucket_uri, relative_path)
        bucket_name, blob_path = parse_gcs_uri(gcs_uri)
        upload_media_file_to_gcs(bucket_name, blob_path, image_bytes, mime_type)
        uris.append(gcs_uri)
    return uris


def compile_cad_prompt(
    *,
    user_requirement: str,
    feedback: str = "",
    current_prompt: str = "",
) -> tuple[str, str, str]:
    """Compile English and negative prompts via LLM. Returns (raw_text, positive, negative)."""
    if feedback.strip():
        if not current_prompt.strip():
            raise ValueError("迭代修改需要提供当前 Prompt。")
        agent_prompt = get_garment_cad_iteration_prompt(current_prompt, feedback)
    else:
        if not user_requirement.strip():
            raise ValueError("请填写制图需求。")
        agent_prompt = get_garment_cad_prompt(user_requirement)

    raw_text = generate_text(agent_prompt)
    positive, negative = parse_cad_prompt_response(raw_text)
    if not positive.strip():
        raise ValueError("未能编译有效的制图 Prompt，请调整需求后重试。")
    return raw_text, positive, negative


def generate_cad_image(
    *,
    session_id: str,
    compiled_prompt: str,
    negative_prompt: str = DEFAULT_NEGATIVE_PROMPT,
    reference_gcs_uris: list[str] | None = None,
    reference_mime_types: list[str] | None = None,
    image_model: str | None = None,
) -> dict[str, str | bytes]:
    """Generate one garment CAD technical flat sketch image."""
    bucket_uri = os.getenv("MEDIA_FILES_BUCKET_GCS_URI")
    output_folder = Path(os.getenv("OUTPUT_FOLDER", "outputs"))
    output_folder.mkdir(parents=True, exist_ok=True)

    if not bucket_uri:
        raise ValueError("MEDIA_FILES_BUCKET_GCS_URI environment variable is not set.")

    image_prompt = (
        f"{compiled_prompt.strip()}\n\n"
        f"Negative prompt: {negative_prompt.strip()}"
    )
    reference_labels = None
    effective_uris = reference_gcs_uris or None
    effective_mimes = reference_mime_types or None
    if effective_uris:
        reference_labels = [CAD_REFERENCE_LABEL] * len(effective_uris)

    generated = generate_image_from_prompt(
        prompt=image_prompt,
        model_key=image_model,
        aspect_ratio="1:1",
        output_gcs_uri=bucket_uri,
        gcs_blob_path=f"garment_cad/{session_id}/garment_cad_1.png",
        reference_image_uris=effective_uris,
        reference_mime_types=effective_mimes,
        reference_part_labels=reference_labels,
    )
    gcs_uri = generated["gcs_uri"]
    if not gcs_uri:
        raise ValueError("美工图生成失败：缺少 GCS URI。")

    image_bytes = generated["bytes"]
    mime_type = generated["mime_type"]
    filename = "garment_cad_1.png"
    output_path = output_folder / filename
    Image.open(BytesIO(image_bytes)).save(output_path)
    logger.info("Saved garment CAD image to %s", output_path)

    return {
        "filename": filename,
        "gcs_uri": gcs_uri,
        "mime_type": mime_type,
        "bytes": image_bytes,
    }
