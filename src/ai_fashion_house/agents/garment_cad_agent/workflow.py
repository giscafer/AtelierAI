import asyncio
import base64
import logging
from collections.abc import Awaitable, Callable

from ai_fashion_house.agents.garment_cad_agent.prompts import format_cad_prompt_summary
from ai_fashion_house.agents.garment_cad_agent.tools import (
    MAX_CAD_REFERENCE_IMAGES,
    compile_cad_prompt,
    generate_cad_image,
    upload_reference_images,
)

logger = logging.getLogger(__name__)

ProgressCallback = Callable[[str, str], Awaitable[None]]


async def run_garment_cad_generation(
    images: list[dict[str, str]],
    session_id: str,
    user_requirement: str = "",
    feedback: str = "",
    current_prompt: str = "",
    image_model: str | None = None,
    *,
    emit_log: ProgressCallback | None = None,
) -> dict:
    """Compile CAD prompts and generate one technical flat sketch image."""

    async def progress(stage: str, message: str) -> None:
        if emit_log:
            await emit_log(stage, message)

    is_iteration = bool(feedback.strip())
    if is_iteration:
        if not current_prompt.strip():
            raise ValueError("迭代修改需要提供当前 Prompt。")
    elif not user_requirement.strip():
        raise ValueError("请填写制图需求。")

    if len(images) > MAX_CAD_REFERENCE_IMAGES:
        raise ValueError(f"服装美工图最多支持 {MAX_CAD_REFERENCE_IMAGES} 张参考图。")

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
            "filename": f"cad_reference_{index}.png",
            "mime_type": mime_type,
            "section_name": f"参考图 {index}",
            "section_key": "cad_reference",
            "caption": f"参考图 {index}",
            "content": base64.b64encode(image_bytes).decode("utf-8"),
            "is_reference": True,
        }
        for index, (image_bytes, mime_type) in enumerate(decoded, start=1)
    ]

    reference_uris: list[str] = []
    if decoded:
        await progress("upload", "正在上传参考图…")
        reference_uris = await asyncio.to_thread(upload_reference_images, decoded, session_id)
        logger.info("Uploaded %s reference image(s) for garment CAD session %s", len(reference_uris), session_id)

    await progress("compile", "正在编译 CAD 制图 Prompt…")
    _, compiled_prompt, negative_prompt = await asyncio.to_thread(
        compile_cad_prompt,
        user_requirement=user_requirement,
        feedback=feedback,
        current_prompt=current_prompt,
    )
    logger.info("CAD prompt compiled for session %s (iteration=%s)", session_id, is_iteration)

    await progress("generate", "正在生成服装美工图…")
    generated = await asyncio.to_thread(
        generate_cad_image,
        session_id=session_id,
        compiled_prompt=compiled_prompt,
        negative_prompt=negative_prompt,
        reference_gcs_uris=reference_uris or None,
        reference_mime_types=mime_types or None,
        image_model=image_model,
    )

    await progress("save", "正在整理生成结果…")

    result_artifact = {
        "filename": generated["filename"],
        "mime_type": generated["mime_type"],
        "section_name": "美工图",
        "section_key": "cad_result",
        "caption": "服装美工图",
        "content": base64.b64encode(generated["bytes"]).decode("utf-8"),
    }

    summary = format_cad_prompt_summary(
        user_requirement=user_requirement,
        compiled_prompt=compiled_prompt,
        negative_prompt=negative_prompt,
        is_iteration=is_iteration,
    )

    return {
        "session_id": session_id,
        "user_requirement": user_requirement.strip(),
        "compiled_prompt": compiled_prompt,
        "negative_prompt": negative_prompt,
        "prompt_summary": summary,
        "reference_artifacts": reference_artifacts,
        "artifacts": [result_artifact],
    }
