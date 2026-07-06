import base64
import logging

from ai_fashion_house.agents.garment_three_view_agent.tools import (
    MAX_REFERENCE_IMAGES,
    generate_three_view_images,
    upload_reference_images,
)

logger = logging.getLogger(__name__)


async def run_three_view_generation(
    images: list[dict[str, str]],
    session_id: str,
    aspect_ratio: str = "",
    user_requirement: str = "",
    image_model: str | None = None,
) -> dict:
    """Upload reference and generate composite three-view sheets."""
    if not images:
        raise ValueError("请至少上传一张服装参考图。")
    if len(images) > MAX_REFERENCE_IMAGES:
        raise ValueError(f"最多支持 {MAX_REFERENCE_IMAGES} 张参考图。")

    decoded: list[tuple[bytes, str]] = []
    mime_types: list[str] = []
    for item in images:
        image_b64 = item.get("data") or item.get("image")
        mime_type = item.get("mime_type", "image/png")
        if not image_b64:
            raise ValueError("参考图数据无效。")
        decoded.append((base64.b64decode(image_b64), mime_type))
        mime_types.append(mime_type)

    reference_uris = upload_reference_images(decoded, session_id)
    logger.info("Uploaded %s reference image(s) for session %s", len(reference_uris), session_id)

    view_images = await generate_three_view_images(
        session_id,
        reference_gcs_uris=reference_uris,
        reference_mime_types=mime_types,
        aspect_ratio=aspect_ratio,
        user_requirement=user_requirement,
        image_model=image_model,
    )

    artifacts = [
        {
            "filename": img["filename"],
            "mime_type": img["mime_type"],
            "section_name": img["section_name"],
            "caption": img["caption"],
            "sort_order": img.get("sort_order"),
            "content": base64.b64encode(img["bytes"]).decode("utf-8"),
        }
        for img in view_images
    ]

    return {
        "session_id": session_id,
        "artifacts": artifacts,
    }
