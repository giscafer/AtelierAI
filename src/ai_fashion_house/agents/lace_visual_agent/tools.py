import logging
import os
import time
from io import BytesIO
from pathlib import Path
from typing import Optional

from google.genai import types
from google.genai.errors import ClientError
from PIL import Image

from ai_fashion_house.agents.lace_visual_agent.prompts import (
    get_fabric_analysis_prompt,
    get_garment_image_prompt,
    get_scene_video_prompt,
)
from ai_fashion_house.utils.gcp_utils import (
    download_media_file_from_gcs,
    get_authenticated_genai_client,
    parse_gcs_uri,
    resolve_gcs_output_uri,
    upload_media_file_to_gcs,
)

logger = logging.getLogger(__name__)

genai_client = get_authenticated_genai_client()


def upload_reference_image(image_bytes: bytes, mime_type: str, session_id: str) -> str:
    """Upload user reference image to GCS and return its URI."""
    bucket_uri = os.getenv("MEDIA_FILES_BUCKET_GCS_URI")
    if not bucket_uri:
        raise ValueError("MEDIA_FILES_BUCKET_GCS_URI environment variable is not set.")

    ext = "png" if "png" in mime_type else "jpg"
    relative_path = f"lace_visual/{session_id}/reference.{ext}"
    gcs_uri = resolve_gcs_output_uri(bucket_uri, relative_path)
    bucket_name, blob_path = parse_gcs_uri(gcs_uri)
    upload_media_file_to_gcs(bucket_name, blob_path, image_bytes, mime_type)
    return gcs_uri


def analyze_lace_fabric(image_gcs_uri: str) -> str:
    """Use Gemini vision to analyze lace fabric proportions and characteristics."""
    mime_type = "image/png" if image_gcs_uri.endswith(".png") else "image/jpeg"
    response = genai_client.models.generate_content(
        model="gemini-2.5-flash",
        contents=[
            types.Part.from_uri(file_uri=image_gcs_uri, mime_type=mime_type),
            types.Part.from_text(text=get_fabric_analysis_prompt()),
        ],
    )
    return response.text or ""


async def generate_garment_images(
    fabric_analysis: str,
    session_id: str,
) -> list[dict[str, str]]:
    """Generate 4 editorial garment images based on fabric analysis."""
    bucket_uri = os.getenv("MEDIA_FILES_BUCKET_GCS_URI")
    output_folder = Path(os.getenv("OUTPUT_FOLDER", "outputs"))
    output_folder.mkdir(parents=True, exist_ok=True)

    if not bucket_uri:
        raise ValueError("MEDIA_FILES_BUCKET_GCS_URI environment variable is not set.")

    results: list[dict[str, str]] = []

    for i in range(1, 5):
        prompt = get_garment_image_prompt(fabric_analysis, i)
        response = genai_client.models.generate_images(
            model=os.getenv("IMAGEN_MODEL_ID", "gemini-2.5-flash-image"),
            prompt=prompt,
            config=types.GenerateImagesConfig(
                aspect_ratio="3:4",
                number_of_images=1,
                output_gcs_uri=bucket_uri,
            ),
        )
        if not response.generated_images:
            raise RuntimeError(f"No image generated for variation {i}.")

        image = response.generated_images[0].image
        gcs_uri = image.gcs_uri
        if not gcs_uri:
            raise ValueError(f"Missing GCS URI for garment image {i}.")

        bucket_name, blob_path = parse_gcs_uri(gcs_uri)
        image_bytes, image_mime = download_media_file_from_gcs(bucket_name, blob_path)

        filename = f"garment_image_{i}.png"
        local_path = output_folder / filename
        Image.open(BytesIO(image_bytes)).save(local_path)
        logger.info("Saved garment image %s to %s", i, local_path)

        results.append({
            "filename": filename,
            "gcs_uri": gcs_uri,
            "mime_type": image_mime,
            "bytes": image_bytes,
        })

    return results


def _try_generate_video(prompt: str, gcs_image_uri: Optional[str] = None) -> types.Video:
    bucket_uri = os.getenv("MEDIA_FILES_BUCKET_GCS_URI")
    if not bucket_uri:
        raise ValueError("MEDIA_FILES_BUCKET_GCS_URI environment variable is not set.")

    image_input = None
    if gcs_image_uri:
        image_input = types.Image(gcs_uri=gcs_image_uri, mime_type="image/png")

    operation = genai_client.models.generate_videos(
        model=os.getenv("VEO2_MODEL_ID", "veo-3.0-generate-preview"),
        prompt=prompt,
        image=image_input,
        config=types.GenerateVideosConfig(
            number_of_videos=1,
            person_generation="allow_adult",
            aspect_ratio="16:9",
            duration_seconds=8,
            output_gcs_uri=bucket_uri,
        ),
    )

    while not operation.done:
        time.sleep(20)
        operation = genai_client.operations.get(operation)
        if operation.error:
            raise ClientError(f"Video generation failed: {operation.error}")

    response = operation.response
    if not response or not response.generated_videos:
        raise RuntimeError("No videos were generated.")

    return response.generated_videos[0].video


async def generate_scene_video(image_gcs_uri: str, scene_description: str) -> dict:
    """Generate a cinematic video from selected garment image and scene description."""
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

    filename = "lace_visual_video.mp4"
    local_path = output_folder / filename
    local_path.write_bytes(video_bytes)
    logger.info("Saved lace visual video to %s", local_path)

    return {
        "filename": filename,
        "gcs_uri": video_gcs_uri,
        "mime_type": video_mime,
        "bytes": video_bytes,
    }
