import asyncio
import base64
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from ai_fashion_house.agents.fabric_weaver_agent.tools import (
    MAX_REFERENCE_IMAGES,
    analyze_fabric_dna,
    analyze_fabric_for_try_on,
    analyze_fabric_reference,
    analyze_model_scene,
    generate_garment_images,
    generate_pattern_variation_grid,
    generate_scene_video,
    generate_try_on_image,
    upload_reference_images,
    upload_try_on_images,
)

logger = logging.getLogger(__name__)


@dataclass
class FabricWeaverSession:
    session_id: str
    reference_image_gcs_uris: list[str] = field(default_factory=list)
    model_image_gcs_uri: str = ""
    fabric_analysis: str = ""
    garment_images: list[dict] = field(default_factory=list)
    try_on_images: list[dict] = field(default_factory=list)


_sessions: dict[str, FabricWeaverSession] = {}


def get_session(session_id: str) -> FabricWeaverSession | None:
    return _sessions.get(session_id)


ProgressCallback = Callable[[str, str], Awaitable[None]]


async def run_garment_generation(
    images: list[dict[str, str]],
    session_id: str,
    extra_constraints: str = "",
    include_grid: bool = True,
    recolor_fabric: bool = False,
    fabric_color: str = "#C4A77D",
    fabric_pantone: str = "",
    display_scene: str = "runway",
    *,
    emit_log: ProgressCallback | None = None,
) -> dict:
    """Upload references, analyze fabric, and generate garment images."""

    async def progress(stage: str, message: str) -> None:
        if emit_log:
            await emit_log(stage, message)

    if not images:
        raise ValueError("请至少上传一张面料参考图。")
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

    await progress("upload", "正在上传面料参考图…")
    reference_uris = await asyncio.to_thread(upload_reference_images, decoded, session_id)
    logger.info("Uploaded %s reference image(s) for session %s", len(reference_uris), session_id)

    await progress("analyze", "正在解析面料比例与质感…")
    fabric_analysis = await asyncio.to_thread(
        analyze_fabric_reference, reference_uris, mime_types
    )
    logger.info("Fabric analysis complete for session %s", session_id)

    await progress("generate", "开始生成成衣效果图…")
    garment_images = await generate_garment_images(
        fabric_analysis,
        session_id,
        extra_constraints=extra_constraints,
        reference_gcs_uris=reference_uris,
        reference_mime_types=mime_types,
        include_grid=include_grid,
        recolor_fabric=recolor_fabric,
        fabric_color=fabric_color,
        fabric_pantone=fabric_pantone,
        display_scene=display_scene,
        emit_log=emit_log,
    )

    await progress("save", "正在整理生成结果…")

    session = FabricWeaverSession(
        session_id=session_id,
        reference_image_gcs_uris=reference_uris,
        fabric_analysis=fabric_analysis,
        garment_images=garment_images,
    )
    _sessions[session_id] = session

    artifacts = [
        {
            "filename": img["filename"],
            "mime_type": img["mime_type"],
            "section_name": "成衣效果图",
            "caption": img["filename"],
            "is_grid": img.get("is_grid", False),
            "content": base64.b64encode(img["bytes"]).decode("utf-8"),
        }
        for img in garment_images
    ]

    return {
        "session_id": session_id,
        "fabric_analysis": fabric_analysis,
        "artifacts": artifacts,
    }


async def run_video_from_gcs_uri(gcs_uri: str, scene_description: str) -> dict:
    """Generate a motion video directly from a GCS image URI (library reuse)."""
    if not scene_description.strip():
        raise ValueError("请填写视频场景描述。")

    video = await generate_scene_video(gcs_uri, scene_description.strip())

    artifact = {
        "filename": video["filename"],
        "mime_type": video["mime_type"],
        "section_name": "动态展示视频",
        "content": base64.b64encode(video["bytes"]).decode("utf-8"),
    }

    return {
        "gcs_uri": gcs_uri,
        "scene_description": scene_description,
        "artifacts": [artifact],
    }


async def run_video_generation(
    session_id: str,
    selected_image: int,
    scene_description: str,
    *,
    emit_log: ProgressCallback | None = None,
) -> dict:
    """Generate video from a previously generated garment image."""

    async def progress(stage: str, message: str) -> None:
        if emit_log:
            await emit_log(stage, message)

    session = _sessions.get(session_id)
    if not session:
        raise ValueError("未找到会话，请先生成成衣效果图或完成模特换装。")

    available_images = session.try_on_images or session.garment_images
    if not available_images:
        raise ValueError("当前会话没有可用的成衣图，请先生成成衣效果图或完成模特换装。")

    if not 1 <= selected_image <= len(available_images):
        raise ValueError(f"请选择 1 到 {len(available_images)} 之间的成衣图。")

    if not scene_description.strip():
        raise ValueError("请填写视频场景描述。")

    selected = available_images[selected_image - 1]
    await progress("prepare", f"已选择成衣图 {selected_image}，正在准备视频生成…")
    await progress("generate", "正在调用视频生成模型，请稍候…")
    video = await generate_scene_video(selected["gcs_uri"], scene_description.strip())
    await progress("save", "正在保存视频结果…")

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


async def run_pattern_variation_generation(
    images: list[dict[str, str]],
    session_id: str,
    design_direction: str = "",
    variation_strategy: str = "balanced",
    recolor_fabric: bool = False,
    fabric_color: str = "#C4A77D",
    fabric_pantone: str = "",
    *,
    emit_log: ProgressCallback | None = None,
) -> dict:
    """Upload references, analyze Fabric DNA, and generate a 2x2 pattern variation board."""

    async def progress(stage: str, message: str) -> None:
        if emit_log:
            await emit_log(stage, message)

    if not images:
        raise ValueError("请至少上传一张面料参考图。")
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

    await progress("upload", "正在上传布料参考图…")
    reference_uris = await asyncio.to_thread(upload_reference_images, decoded, session_id)
    logger.info("Uploaded %s reference image(s) for pattern variations session %s", len(reference_uris), session_id)

    await progress("analyze", "正在解析面料 Fabric DNA…")
    fabric_dna = await asyncio.to_thread(analyze_fabric_dna, reference_uris, mime_types)
    logger.info("Fabric DNA analysis complete for session %s", session_id)

    await progress("generate", "正在生成四宫格花纹设计稿…")
    grid_image = await asyncio.to_thread(
        generate_pattern_variation_grid,
        fabric_dna,
        session_id,
        design_direction=design_direction,
        variation_strategy=variation_strategy,
        recolor_fabric=recolor_fabric,
        fabric_color=fabric_color,
        fabric_pantone=fabric_pantone,
        reference_gcs_uris=reference_uris,
        reference_mime_types=mime_types,
    )

    await progress("save", "正在整理生成结果…")

    session = FabricWeaverSession(
        session_id=session_id,
        reference_image_gcs_uris=reference_uris,
        fabric_analysis=fabric_dna,
        garment_images=[],
    )
    _sessions[session_id] = session

    artifact = {
        "filename": grid_image["filename"],
        "mime_type": grid_image["mime_type"],
        "section_name": "面料花纹设计稿",
        "caption": "",
        "notes": "四宫格花纹变体设计稿：保留材质 DNA，展示四个不同花型方向。",
        "is_grid": True,
        "content": base64.b64encode(grid_image["bytes"]).decode("utf-8"),
    }

    return {
        "session_id": session_id,
        "fabric_dna": fabric_dna,
        "artifacts": [artifact],
    }


async def run_try_on_generation(
    model_image: dict[str, str],
    fabric_image: dict[str, str],
    session_id: str,
    extra_constraints: str = "",
    *,
    emit_log: ProgressCallback | None = None,
) -> dict:
    """Upload model + fabric, analyze both, and generate one try-on image."""

    async def progress(stage: str, message: str) -> None:
        if emit_log:
            await emit_log(stage, message)

    model_b64 = model_image.get("data") or model_image.get("image")
    fabric_b64 = fabric_image.get("data") or fabric_image.get("image")
    model_mime = model_image.get("mime_type", "image/png")
    fabric_mime = fabric_image.get("mime_type", "image/png")
    if not model_b64 or not fabric_b64:
        raise ValueError("模特图或布料图数据无效。")

    model_decoded = (base64.b64decode(model_b64), model_mime)
    fabric_decoded = (base64.b64decode(fabric_b64), fabric_mime)

    await progress("upload", "正在上传模特图与布料图…")
    model_uri, fabric_uri = await asyncio.to_thread(
        upload_try_on_images,
        model_decoded,
        fabric_decoded,
        session_id,
    )
    logger.info("Uploaded try-on references for session %s", session_id)

    await progress("analyze", "正在解析模特场景与面料规格…")
    model_analysis, fabric_analysis = await asyncio.gather(
        asyncio.to_thread(analyze_model_scene, model_uri, model_mime),
        asyncio.to_thread(analyze_fabric_for_try_on, fabric_uri, fabric_mime),
    )
    combined_analysis = f"{model_analysis}\n\n---\n\n{fabric_analysis}"
    logger.info("Try-on analysis complete for session %s", session_id)

    await progress("generate", "正在生成模特换装效果图…")
    try_on_image = await asyncio.to_thread(
        generate_try_on_image,
        model_analysis,
        fabric_analysis,
        session_id,
        extra_constraints=extra_constraints,
        model_image_bytes=model_decoded[0],
        fabric_image_bytes=fabric_decoded[0],
        model_mime_type=model_mime,
        fabric_mime_type=fabric_mime,
    )

    await progress("save", "正在整理生成结果…")

    session = FabricWeaverSession(
        session_id=session_id,
        model_image_gcs_uri=model_uri,
        reference_image_gcs_uris=[fabric_uri],
        fabric_analysis=fabric_analysis,
        try_on_images=[try_on_image],
    )
    _sessions[session_id] = session

    artifact = {
        "filename": try_on_image["filename"],
        "mime_type": try_on_image["mime_type"],
        "section_name": "模特换装",
        "caption": try_on_image["filename"],
        "is_grid": False,
        "content": base64.b64encode(try_on_image["bytes"]).decode("utf-8"),
    }

    return {
        "session_id": session_id,
        "analysis": combined_analysis,
        "artifacts": [artifact],
    }
