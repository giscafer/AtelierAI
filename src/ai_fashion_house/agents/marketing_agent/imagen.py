import asyncio
import logging
import os
import typing
from io import BytesIO
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv, find_dotenv
from google.adk.tools import ToolContext
from google.genai import types
from PIL import Image

from ai_fashion_house.utils.genai_client import generate_image_from_prompt

logger = logging.getLogger(__name__)

load_dotenv(find_dotenv())


async def save_generated_image(
    image_bytes: bytes,
    image_mime_type: str,
    output_folder: Path,
    tool_context: Optional[ToolContext] = None,
) -> None:
    """Save generated images locally and optionally as an ADK artifact."""
    if tool_context:
        await tool_context.save_artifact("generated_image.png", types.Part.from_bytes(
            data=image_bytes, mime_type=image_mime_type
        ))

    image = Image.open(BytesIO(image_bytes))
    output_path = output_folder / "generated_image.png"
    image.save(output_path)
    logger.info(f"Image saved to {output_path} successfully.")


async def generate_image(enhanced_prompt: str, tool_context: Optional[ToolContext] = None) -> typing.Dict[str, str]:
    """
    Generate an image using a text prompt. Optionally save the result via a ToolContext.

    Args:
        enhanced_prompt (str): A descriptive text prompt for image generation.
        tool_context (Optional[ToolContext]): Optional context to save the artifact remotely.

    Returns:
        dict[str, str]: A dictionary containing the status and message of the operation.
    """
    media_files_bucket_gs_uri = os.getenv("MEDIA_FILES_BUCKET_GCS_URI", None)
    media_files_local_path = Path(os.getenv("OUTPUT_FOLDER", "outputs"))
    media_files_local_path.mkdir(parents=True, exist_ok=True)

    if not media_files_bucket_gs_uri:
        raise ValueError("MEDIA_FILES_BUCKET_GCS_URI environment variable is not set.")
    try:
        if not enhanced_prompt.strip():
            raise ValueError("Prompt must not be empty.")
        generated = generate_image_from_prompt(
            prompt=enhanced_prompt,
            aspect_ratio="16:9",
            output_gcs_uri=media_files_bucket_gs_uri,
            gcs_blob_path="marketing/generated_image.png",
        )
        image_gcs_uri = generated["gcs_uri"]
        await save_generated_image(
            generated["bytes"],
            generated["mime_type"],
            media_files_local_path,
            tool_context,
        )

        if tool_context and image_gcs_uri:
            tool_context.state["generated_image_url"] = image_gcs_uri

        return {
            "status": "success",
            "message": "Image generated and saved successfully.",
            "image_gcs_uri": image_gcs_uri
        }
    except Exception as e:
        logger.error(f"Error generating image: {e}")
        return {
            "status": "error",
            "message": str(e),
            "image_gcs_uri": None
        }

if __name__ == "__main__":
    test_prompt = "A futuristic cityscape at sunset, with flying cars and neon lights."
    output = asyncio.run(generate_image(test_prompt))
    print(output)
