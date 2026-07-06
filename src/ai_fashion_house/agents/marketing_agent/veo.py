import asyncio
import logging
import mimetypes
import os
from pathlib import Path
from typing import Optional

import aiofiles
from dotenv import load_dotenv, find_dotenv
from google.adk.tools import ToolContext
from google.genai import types

from ai_fashion_house.agents.marketing_agent.prompts import get_image_caption_prompt
from ai_fashion_house.utils.fal_client import GeneratedVideo, generate_video_with_fallback
from ai_fashion_house.utils.genai_client import generate_vision_from_gcs
from ai_fashion_house.utils.gcp_utils import (
    parse_gcs_uri,
    upload_media_file_to_gcs,
)

load_dotenv(find_dotenv())

logger = logging.getLogger(__name__)


def caption_image(image_uri: str) -> str:
    """Use Gemini to generate a fashion-themed caption prompt from an image."""
    return generate_vision_from_gcs(
        image_uri,
        get_image_caption_prompt(),
        mime_type="image/png",
    )


async def save_generated_video(
    video: GeneratedVideo,
    output_folder: Path,
    tool_context: Optional[ToolContext] = None,
) -> None:
    """Save generated video locally and optionally as an ADK artifact."""
    video_gcs_uri = video.uri
    if not video_gcs_uri:
        raise ValueError("Video GCS URI is not provided in the generated video object.")

    video_bytes = video.bytes
    video_mime_type = video.mime_type
    if tool_context:
        await tool_context.save_artifact(
            "generated_video.mp4",
            types.Part.from_bytes(data=video_bytes, mime_type=video_mime_type),
        )
        tool_context.state["generated_video_url"] = video_gcs_uri

    output_path = output_folder / "generated_video.mp4"
    async with aiofiles.open(output_path, "wb") as out_file:
        await out_file.write(video_bytes)
    logger.info("Video saved to %s successfully.", output_path)


async def generate_video(image_gcs_uri: str, tool_context: Optional[ToolContext] = None):
    """Generate a fashion-themed video from an input image via fal.ai."""
    try:
        media_files_local_path = Path(os.getenv("OUTPUT_FOLDER", "outputs"))

        if not os.getenv("MEDIA_FILES_BUCKET_GCS_URI"):
            raise ValueError("MEDIA_FILES_BUCKET_GCS_URI environment variable is not set.")

        logger.info("Attempting to generate video from image...")
        prompt = "The fashion model in the image walks toward the camera with a smile."
        try:
            generated_video = generate_video_with_fallback(
                prompt,
                gcs_image_uri=image_gcs_uri,
            )
        except Exception as exc:
            logger.warning("Initial video generation failed: %s", exc)
            logger.info("Retrying with Gemini-generated prompt...")
            prompt = caption_image(image_gcs_uri)
            generated_video = generate_video_with_fallback(prompt, gcs_image_uri=None)

        await save_generated_video(generated_video, media_files_local_path, tool_context)
        logger.info("Video generation response: %s", generated_video.uri)
        return {
            "status": "success",
            "message": "Video generated successfully",
            "video_gcs_uri": generated_video.uri,
        }
    except Exception as e:
        logger.exception("Error in generate_video")
        return {"status": "error", "message": str(e)}


async def main():
    """Main entry point for the script."""
    media_files_bucket_gs_uri = os.getenv("MEDIA_FILES_BUCKET_GCS_URI", None)

    test_image_path = "/Users/haruiz/open-source/ai-fashion-house/outputs/generated_image_1.png"
    async with aiofiles.open(test_image_path, "rb") as f:
        image_bytes = await f.read()
    image_mimetype = mimetypes.guess_type(test_image_path)[0]
    image_gcs_path = f"{media_files_bucket_gs_uri}/{os.path.basename(test_image_path)}"
    bucket_name, blob_path = parse_gcs_uri(image_gcs_path)
    upload_media_file_to_gcs(
        bucket_name=bucket_name,
        blob_path=blob_path,
        media_bytes=image_bytes,
        mime_type=image_mimetype,
    )
    output = await generate_video(image_gcs_path)
    print(output)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
