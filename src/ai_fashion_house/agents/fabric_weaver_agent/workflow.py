import asyncio
import base64
import contextlib
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from ai_fashion_house.agents.fabric_weaver_agent.tools import (
    MAX_PATTERN_REFERENCE_IMAGES,
    MAX_REFERENCE_IMAGES,
    _infer_idm_vton_category,
    analyze_fabric_dna,
    analyze_fabric_reference,
    compile_pattern_edit_spec,
    generate_garment_images,
    generate_pattern_variation_images,
    generate_scene_video,
    generate_try_on_flat_garment,
    generate_try_on_idm_vton,
    pattern_variation_output_count,
    plan_pattern_variations,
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
    image_model: str | None = None,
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
        image_model=image_model,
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


async def run_video_from_gcs_uri(
    gcs_uri: str,
    scene_description: str,
    *,
    video_model: str | None = None,
) -> dict:
    """Generate a motion video directly from a GCS image URI (library reuse)."""
    if not scene_description.strip():
        raise ValueError("请填写视频场景描述。")

    video = await generate_scene_video(
        gcs_uri,
        scene_description.strip(),
        video_model=video_model,
    )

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
    video_model: str | None = None,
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
    video = await generate_scene_video(
        selected["gcs_uri"],
        scene_description.strip(),
        video_model=video_model,
    )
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
    recolor_fabric: bool = False,
    fabric_color: str = "#C4A77D",
    fabric_pantone: str = "",
    image_model: str | None = None,
    *,
    emit_log: ProgressCallback | None = None,
) -> dict:
    """Upload references, analyze Fabric DNA, and generate pattern variation images."""

    async def progress(stage: str, message: str) -> None:
        if emit_log:
            await emit_log(stage, message)

    if not images:
        raise ValueError("请至少上传一张面料参考图。")
    if len(images) > MAX_PATTERN_REFERENCE_IMAGES:
        raise ValueError(f"花纹变体设计最多支持 {MAX_PATTERN_REFERENCE_IMAGES} 张参考图。")
    if not recolor_fabric and not design_direction.strip():
        raise ValueError("请填写设计方向。")

    decoded: list[tuple[bytes, str]] = []
    mime_types: list[str] = []
    for item in images:
        image_b64 = item.get("data") or item.get("image")
        mime_type = item.get("mime_type", "image/png")
        if not image_b64:
            raise ValueError("参考图数据无效。")
        decoded.append((base64.b64decode(image_b64), mime_type))
        mime_types.append(mime_type)

    reference_artifacts = [
        {
            "filename": f"pattern_reference_{index}.png",
            "mime_type": mime_type,
            "section_name": f"参考图 {index}",
            "section_key": "pattern_reference",
            "caption": f"参考图 {index}",
            "content": base64.b64encode(image_bytes).decode("utf-8"),
            "is_reference": True,
        }
        for index, (image_bytes, mime_type) in enumerate(decoded, start=1)
    ]

    await progress("upload", "正在上传布料参考图…")
    reference_uris = await asyncio.to_thread(upload_reference_images, decoded, session_id)
    logger.info("Uploaded %s reference image(s) for pattern variations session %s", len(reference_uris), session_id)

    await progress("analyze", "正在解析面料 Fabric DNA…")
    fabric_dna = await asyncio.to_thread(
        analyze_fabric_dna,
        reference_uris,
        mime_types,
        design_direction=design_direction,
    )
    logger.info("Fabric DNA analysis complete for session %s", session_id)

    edit_spec = ""
    if design_direction.strip():
        await progress("compile", "正在编译分层编辑规格…")
        edit_spec = await asyncio.to_thread(
            compile_pattern_edit_spec,
            reference_uris,
            mime_types,
            design_direction=design_direction,
            fabric_dna=fabric_dna,
        )
        logger.info("Pattern edit spec compiled for session %s", session_id)

    output_count = pattern_variation_output_count(recolor_fabric=recolor_fabric)
    variation_plan_text = ""
    variant_briefs: list[str] = [""] * output_count
    if output_count > 1:
        await progress("plan", "正在根据设计方向规划花型变体…")
        variation_plan_text, variant_briefs = await asyncio.to_thread(
            plan_pattern_variations,
            fabric_dna,
            design_direction=design_direction,
            variant_count=output_count,
            edit_spec=edit_spec,
        )
        logger.info("Pattern variation plan complete for session %s", session_id)

    await progress("generate", f"正在生成 {output_count} 张花纹设计稿…")
    generated_images = await asyncio.to_thread(
        generate_pattern_variation_images,
        fabric_dna,
        session_id,
        design_direction=design_direction,
        variant_briefs=variant_briefs,
        recolor_fabric=recolor_fabric,
        fabric_color=fabric_color,
        fabric_pantone=fabric_pantone,
        reference_gcs_uris=reference_uris,
        reference_mime_types=mime_types,
        edit_spec=edit_spec,
        image_model=image_model,
    )

    await progress("save", "正在整理生成结果…")

    session = FabricWeaverSession(
        session_id=session_id,
        reference_image_gcs_uris=reference_uris,
        fabric_analysis=fabric_dna,
        garment_images=[],
    )
    _sessions[session_id] = session

    result_artifacts = []
    for index, image in enumerate(generated_images, start=1):
        result_artifacts.append({
            "filename": image["filename"],
            "mime_type": image["mime_type"],
            "section_name": f"花纹设计稿 {index}",
            "section_key": "pattern_result",
            "caption": f"花纹设计稿 {index}",
            "notes": design_direction.strip() or "布料换色",
            "is_grid": False,
            "content": base64.b64encode(image["bytes"]).decode("utf-8"),
        })

    return {
        "session_id": session_id,
        "fabric_dna": fabric_dna,
        "edit_spec": edit_spec,
        "variation_plan": variation_plan_text,
        "design_direction": design_direction.strip(),
        "reference_artifacts": reference_artifacts,
        "artifacts": result_artifacts,
    }


_TRY_ON_CATEGORY_LABELS = {
    "upper_body": "上装",
    "lower_body": "下装",
    "dresses": "连衣裙",
}


def _artifact_from_image(
    img: dict,
    *,
    section_name: str,
    section_key: str = "",
    caption: str = "",
) -> dict:
    return {
        "filename": img["filename"],
        "mime_type": img["mime_type"],
        "section_name": section_name,
        "section_key": section_key,
        "caption": caption or img["filename"],
        "is_grid": False,
        "content": base64.b64encode(img["bytes"]).decode("utf-8"),
    }


def _try_on_reference_artifact(
    *,
    filename: str,
    image_bytes: bytes,
    mime_type: str,
    section_name: str,
    section_key: str,
) -> dict:
    return {
        "filename": filename,
        "mime_type": mime_type,
        "section_name": section_name,
        "section_key": section_key,
        "caption": section_name,
        "is_grid": False,
        "content": base64.b64encode(image_bytes).decode("utf-8"),
    }


def _build_try_on_design_brief(
    *,
    from_fabric: bool,
    garment_description: str,
    extra_constraints: str,
    category: str,
    recolor_fabric: bool = False,
    fabric_color: str = "",
    fabric_pantone: str = "",
) -> str:
    parts: list[str] = []
    if from_fabric:
        silhouette = extra_constraints.strip()
        if silhouette:
            parts.append(f"成衣廓形：{silhouette}")
        if recolor_fabric:
            color_part = fabric_pantone.strip() or fabric_color.strip()
            if color_part:
                parts.append(f"布料换色：{color_part}")
    else:
        desc = garment_description.strip()
        if desc:
            parts.append(f"服装描述：{desc}")
        cat_label = _TRY_ON_CATEGORY_LABELS.get(category.strip(), category.strip())
        if cat_label:
            parts.append(f"类别：{cat_label}")
    return " · ".join(parts)


async def _run_idm_vton_with_heartbeat(
    *,
    session_id: str,
    category: str,
    garment_description: str,
    model_image_bytes: bytes,
    garment_image_bytes: bytes,
    progress: ProgressCallback | None,
) -> dict:
    async def heartbeat() -> None:
        tick = 0
        while True:
            await asyncio.sleep(15)
            tick += 1
            if progress:
                await progress("generate", f"换装生成中，请稍候…（约 {tick * 15} 秒）")

    if progress:
        await progress("generate", "正在生成换装效果图…")
    heartbeat_task = asyncio.create_task(heartbeat())
    try:
        return await asyncio.to_thread(
            generate_try_on_idm_vton,
            session_id,
            category=category,
            garment_description=garment_description,
            model_image_bytes=model_image_bytes,
            garment_image_bytes=garment_image_bytes,
        )
    finally:
        heartbeat_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await heartbeat_task


async def run_try_on_generation(
    model_image: dict[str, str],
    reference_image: dict[str, str],
    session_id: str,
    *,
    from_fabric: bool = False,
    extra_constraints: str = "",
    garment_description: str = "",
    category: str = "upper_body",
    recolor_fabric: bool = False,
    fabric_color: str = "#C4A77D",
    fabric_pantone: str = "",
    image_model: str | None = None,
    emit_log: ProgressCallback | None = None,
) -> dict:
    """Model try-on: optional fabric→flat garment (Gemini), then Replicate IDM-VTON."""

    async def progress(stage: str, message: str) -> None:
        if emit_log:
            await emit_log(stage, message)

    model_b64 = model_image.get("data") or model_image.get("image")
    ref_b64 = reference_image.get("data") or reference_image.get("image")
    model_mime = model_image.get("mime_type", "image/png")
    ref_mime = reference_image.get("mime_type", "image/png")
    if not model_b64 or not ref_b64:
        raise ValueError("模特图或参考图数据无效。")

    model_decoded = (base64.b64decode(model_b64), model_mime)
    ref_decoded = (base64.b64decode(ref_b64), ref_mime)

    upload_label = "模特图与布料图" if from_fabric else "模特图与服装图"
    await progress("upload", f"正在上传{upload_label}…")
    model_uri, ref_uri = await asyncio.to_thread(
        upload_try_on_images,
        model_decoded,
        ref_decoded,
        session_id,
    )
    logger.info("Uploaded try-on references for session %s", session_id)

    garment_image_bytes = ref_decoded[0]
    vton_category = category.strip()
    vton_garment_des = garment_description.strip()
    flat_garment: dict | None = None
    ui_artifacts: list[dict] = []
    library_artifacts: list[dict] = [
        _try_on_reference_artifact(
            filename="try_on_model_1.png",
            image_bytes=model_decoded[0],
            mime_type=model_mime,
            section_name="模特图",
            section_key="try_on_model",
        ),
        _try_on_reference_artifact(
            filename="try_on_garment_ref_1.png",
            image_bytes=ref_decoded[0],
            mime_type=ref_mime,
            section_name="布料参考图" if from_fabric else "服装图",
            section_key="try_on_fabric_ref" if from_fabric else "try_on_garment_ref",
        ),
    ]
    design_brief = _build_try_on_design_brief(
        from_fabric=from_fabric,
        garment_description=garment_description,
        extra_constraints=extra_constraints,
        category=category,
        recolor_fabric=recolor_fabric,
            fabric_color=fabric_color,
            fabric_pantone=fabric_pantone,
            image_model=image_model,
        )

    if from_fabric:
        await progress("analyze", "正在解析面料规格…")
        fabric_analysis = await asyncio.to_thread(
            analyze_fabric_reference,
            [ref_uri],
            [ref_mime],
        )
        logger.info("Try-on fabric analysis complete for session %s", session_id)

        await progress("garment", "正在根据面料生成成衣图…")
        flat_garment = await asyncio.to_thread(
            generate_try_on_flat_garment,
            fabric_analysis,
            session_id,
            extra_constraints,
            fabric_gcs_uri=ref_uri,
            fabric_mime=ref_mime,
            recolor_fabric=recolor_fabric,
            fabric_color=fabric_color,
            fabric_pantone=fabric_pantone,
            image_model=image_model,
        )
        garment_image_bytes = flat_garment["bytes"]
        vton_category, _ = _infer_idm_vton_category("", extra_constraints)
        vton_garment_des = extra_constraints.strip() or "fashion garment"
        flat_garment_artifact = _artifact_from_image(
            flat_garment,
            section_name="成衣图",
            section_key="try_on_garment",
            caption="生成的成衣图",
        )
        ui_artifacts.append(flat_garment_artifact)
        library_artifacts.append(flat_garment_artifact)
    else:
        if vton_category not in {"upper_body", "lower_body", "dresses"}:
            raise ValueError("无效的服装类别。")
        if not vton_garment_des:
            raise ValueError("请填写服装描述。")

    try_on_image = await _run_idm_vton_with_heartbeat(
        session_id=session_id,
        category=vton_category,
        garment_description=vton_garment_des,
        model_image_bytes=model_decoded[0],
        garment_image_bytes=garment_image_bytes,
        progress=progress,
    )

    await progress("save", "正在整理生成结果…")

    session = FabricWeaverSession(
        session_id=session_id,
        model_image_gcs_uri=model_uri,
        reference_image_gcs_uris=[ref_uri],
        fabric_analysis="",
        try_on_images=[try_on_image],
    )
    _sessions[session_id] = session

    try_on_artifact = _artifact_from_image(
        try_on_image,
        section_name="模特换装",
        section_key="try_on_result",
        caption="换装结果",
    )
    ui_artifacts.append(try_on_artifact)
    library_artifacts.append(try_on_artifact)

    return {
        "session_id": session_id,
        "artifacts": ui_artifacts,
        "library_artifacts": library_artifacts,
        "design_brief": design_brief,
    }
