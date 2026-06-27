import base64
import logging
from dataclasses import dataclass, field

from ai_fashion_house.agents.lace_visual_agent.tools import (
    analyze_lace_fabric,
    generate_garment_images,
    generate_scene_video,
    upload_reference_image,
)

logger = logging.getLogger(__name__)


@dataclass
class LaceVisualSession:
    session_id: str
    reference_image_gcs_uri: str = ""
    fabric_analysis: str = ""
    garment_images: list[dict] = field(default_factory=list)


_sessions: dict[str, LaceVisualSession] = {}


def get_session(session_id: str) -> LaceVisualSession | None:
    return _sessions.get(session_id)


async def run_garment_generation(image_b64: str, mime_type: str, session_id: str) -> dict:
    """Upload reference, analyze fabric, and generate 4 garment images."""
    image_bytes = base64.b64decode(image_b64)
    reference_uri = upload_reference_image(image_bytes, mime_type, session_id)
    logger.info("Uploaded reference image to %s", reference_uri)

    fabric_analysis = analyze_lace_fabric(reference_uri)
    logger.info("Fabric analysis complete for session %s", session_id)

    garment_images = await generate_garment_images(fabric_analysis, session_id)

    session = LaceVisualSession(
        session_id=session_id,
        reference_image_gcs_uri=reference_uri,
        fabric_analysis=fabric_analysis,
        garment_images=garment_images,
    )
    _sessions[session_id] = session

    artifacts = [
        {
            "filename": img["filename"],
            "mime_type": img["mime_type"],
            "section_name": "成衣效果图",
            "content": base64.b64encode(img["bytes"]).decode("utf-8"),
        }
        for img in garment_images
    ]

    return {
        "session_id": session_id,
        "fabric_analysis": fabric_analysis,
        "artifacts": artifacts,
    }


async def run_video_generation(
    session_id: str,
    selected_image: int,
    scene_description: str,
) -> dict:
    """Generate video from a previously generated garment image."""
    session = _sessions.get(session_id)
    if not session:
        raise ValueError("未找到成衣图会话，请先生成成衣效果图。")

    if not session.garment_images:
        raise ValueError("当前会话没有可用的成衣图，请先生成成衣效果图。")

    if not 1 <= selected_image <= len(session.garment_images):
        raise ValueError(f"请选择 1 到 {len(session.garment_images)} 之间的成衣图。")

    if not scene_description.strip():
        raise ValueError("请填写视频场景描述。")

    selected = session.garment_images[selected_image - 1]
    video = await generate_scene_video(selected["gcs_uri"], scene_description.strip())

    artifact = {
        "filename": video["filename"],
        "mime_type": video["mime_type"],
        "section_name": "动态展示视频",
        "content": base64.b64encode(video["bytes"]).decode("utf-8"),
    }

    return {
        "session_id": session_id,
        "selected_image": selected_image,
        "scene_description": scene_description,
        "artifacts": [artifact],
    }
