"""Workflow runners emitting events through EventEmitter (SSE jobs)."""

from __future__ import annotations

import asyncio
import base64
import logging
import traceback
import uuid

from google.adk.agents import BaseAgent
from google.adk.events.event import Event as ADKEvent
from google.adk.runners import InMemoryRunner
from google.genai import types

from ai_fashion_house.agents.fabric_weaver_agent.workflow import (
    run_garment_generation,
    run_pattern_variation_generation,
    run_try_on_generation,
    run_video_from_gcs_uri,
    run_video_generation,
)
from ai_fashion_house.agents.garment_cad_agent.workflow import run_garment_cad_generation
from ai_fashion_house.agents.garment_three_view_agent.workflow import run_three_view_generation
from ai_fashion_house.agents.marketing_agent.agent import root_agent
from ai_fashion_house.constants.workflows import (
    FABRIC_WEAVER_GARMENT_CAD_COMPLETE,
    FABRIC_WEAVER_IMAGES_COMPLETE,
    FABRIC_WEAVER_PATTERN_VARIATIONS_COMPLETE,
    FABRIC_WEAVER_TRY_ON_COMPLETE,
    FABRIC_WEAVER_VIDEO_COMPLETE,
    FABRIC_WEAVER_WORKFLOW,
)
from ai_fashion_house.utils.fal_client import set_image_model_context, set_video_model_context
from ai_fashion_house.utils.library import (
    find_library_image_by_session_and_filename,
    get_library_item,
    persist_artifacts_to_library,
    persist_video_artifact_to_library,
)
from ai_fashion_house.web.emitter import EventEmitter, QueueEmitter
from ai_fashion_house.web.jobs import Job
from ai_fashion_house.web.settings import APP_NAME
from ai_fashion_house.services.audit_usage import record_workflow_complete, refund_workflow_job

logger = logging.getLogger("AI-Fashion-API")


async def create_adk_session(agent: BaseAgent, user_id: str, session_id: str) -> InMemoryRunner:
    runner = InMemoryRunner(agent=agent, app_name=APP_NAME)
    await runner.session_service.create_session(
        app_name=APP_NAME,
        user_id=user_id,
        session_id=session_id,
    )
    return runner


async def emit_adk_event(event: ADKEvent, emitter: EventEmitter) -> None:
    if not event.content or not event.content.parts:
        return

    part = event.content.parts[0]
    is_final = event.is_final_response()
    payload = {"author": event.author, "is_final": is_final}

    if part.function_call:
        logger.info("Function call: %s", part.function_call.name)
        await emitter.emit(
            "function_call",
            {
                **payload,
                "function_name": part.function_call.name,
                "arguments": part.function_call.args,
            },
        )
    elif part.function_response:
        await emitter.emit(
            "function_response",
            {
                **payload,
                "function_name": part.function_response.name,
                "response": part.function_response.response,
            },
        )
    elif part.text:
        await emitter.emit("text_response", {**payload, "text": part.text})


async def emit_session_artifacts(
    runner: InMemoryRunner,
    user_id: str,
    session_id: str,
    emitter: EventEmitter,
    *,
    library_user_id: str | None = None,
    design_brief: str = "",
) -> None:
    artifact_keys = await runner.artifact_service.list_artifact_keys(
        app_name=APP_NAME,
        user_id=user_id,
        session_id=session_id,
    )

    artifact_sections = {
        "met_rag_results.csv": "designInspirations",
        "moodboard.png": "designInspirations",
        "generated_image.png": "fashionImage",
    }

    desired_sorted_keys = list(artifact_sections.keys())
    ordered_keys = [k for k in desired_sorted_keys if k in artifact_keys]
    extras = [
        k for k in artifact_keys
        if k not in desired_sorted_keys and k != "generated_video.mp4"
    ]
    final_keys = ordered_keys + extras

    for key in final_keys:
        artifact = await runner.artifact_service.load_artifact(
            app_name=APP_NAME,
            user_id=user_id,
            session_id=session_id,
            filename=key,
        )
        logger.info("Sending artifact: %s (%s)", key, artifact.inline_data.mime_type)
        encoded = base64.b64encode(artifact.inline_data.data).decode("utf-8")
        section_key = artifact_sections.get(key)
        artifact_payload = {
            "filename": key,
            "mime_type": artifact.inline_data.mime_type,
            "section_key": section_key,
            "section_name": section_key or key,
            "content": encoded,
        }
        await emitter.emit("artifact", artifact_payload)
        persist_artifacts_to_library(
            [artifact_payload],
            workflow="marketing",
            user_id=library_user_id,
            session_id=session_id,
            design_brief=design_brief,
        )


async def emit_session_state(
    runner: InMemoryRunner,
    user_id: str,
    session_id: str,
    emitter: EventEmitter,
) -> None:
    session = await runner.session_service.get_session(
        app_name=APP_NAME,
        user_id=user_id,
        session_id=session_id,
    )
    state = session.state if session else {}
    logger.info("Sending session state for %s", session_id)
    await emitter.emit("state", state)


def _normalize_images_payload(data: dict) -> list[dict] | None:
    images_payload = data.get("images")
    if not images_payload:
        image_b64 = data.get("image")
        if image_b64:
            images_payload = [{
                "data": image_b64,
                "mime_type": data.get("mime_type", "image/png"),
            }]
    return images_payload


async def run_start_design(job: Job, data: dict) -> None:
    emitter = QueueEmitter(job.queue)
    session_id = data.get("session_id", str(uuid.uuid4()))
    final_status = "failed"

    try:
        prompt = data.get("prompt")
        if not prompt:
            await emitter.emit("error", "No prompt provided to start the session.")
            await emitter.done(job.id, "start_design", status="failed")
            return

        user_id = data.get("user_id") or job.user_id or str(uuid.uuid4())
        logger.info("Starting design session %s for user %s", session_id, user_id)
        final_status = "success"
        set_image_model_context(data.get("image_model"))
        runner = await create_adk_session(root_agent, user_id, session_id)
        user_content = types.Content(role="user", parts=[types.Part(text=prompt)])

        async for event in runner.run_async(
            user_id=user_id,
            session_id=session_id,
            new_message=user_content,
        ):
            await emit_adk_event(event, emitter)
            if event.is_final_response():
                await emit_session_artifacts(
                    runner,
                    user_id,
                    session_id,
                    emitter,
                    library_user_id=job.user_id,
                    design_brief=prompt,
                )
                await emit_session_state(runner, user_id, session_id, emitter)
                break

        await emitter.done(job.id, "start_design", session_id=session_id)
    except Exception as exc:
        logger.error("Design session error: %s", exc)
        logger.debug(traceback.format_exc())
        await emitter.emit("error", f"An error occurred during session: {exc}")
        await emitter.done(job.id, "start_design", status="failed")
        final_status = "failed"
    finally:
        await emitter.close()
        if job.user_id:
            record_workflow_complete(
                job.user_id,
                workflow="start_design",
                job_id=job.id,
                status=final_status,
                session_id=session_id if final_status == "success" else None,
            )

async def run_fabric_weaver_images(job: Job, data: dict) -> None:
    emitter = QueueEmitter(job.queue)
    session_id = data.get("session_id", str(uuid.uuid4()))
    extra_constraints = data.get("extra_constraints", "")
    include_grid = data.get("include_grid", True)
    recolor_fabric = data.get("recolor_fabric", False)
    fabric_color = data.get("fabric_color", "#C4A77D")
    fabric_pantone = data.get("fabric_pantone", "")
    display_scene = data.get("display_scene", "runway")
    image_model = data.get("image_model")
    images_payload = _normalize_images_payload(data)

    if not images_payload:
        await emitter.emit(
            "error",
            {
                "workflow": FABRIC_WEAVER_WORKFLOW,
                "phase": "images",
                "message": "No image provided.",
            },
        )
        await emitter.done(job.id, FABRIC_WEAVER_WORKFLOW, phase="images", status="failed")
        await emitter.close()
        refund_workflow_job(job.user_id, job.id)
        return

    await emitter.emit(
        "log",
        {
            "workflow": FABRIC_WEAVER_WORKFLOW,
            "phase": "images",
            "stage": "upload",
            "message": "正在解析面料比例并生成成衣效果图…",
        },
    )

    async def emit_progress(stage: str, message: str) -> None:
        await emitter.emit(
            "log",
            {
                "workflow": FABRIC_WEAVER_WORKFLOW,
                "phase": "images",
                "stage": stage,
                "message": message,
            },
        )

    try:
        result = await run_garment_generation(
            images_payload,
            session_id,
            extra_constraints,
            include_grid=include_grid,
            recolor_fabric=recolor_fabric,
            fabric_color=fabric_color,
            fabric_pantone=fabric_pantone,
            display_scene=display_scene,
            image_model=image_model,
            emit_log=emit_progress,
        )

        await emitter.emit(
            "text_response",
            {
                "workflow": FABRIC_WEAVER_WORKFLOW,
                "phase": "images",
                "author": "fabric_weaver_director",
                "text": result["fabric_analysis"],
                "is_final": True,
            },
        )

        for artifact in result["artifacts"]:
            await emitter.emit(
                "artifact",
                {"workflow": FABRIC_WEAVER_WORKFLOW, "phase": "images", **artifact},
            )
            await emit_progress(
                "save",
                f"已生成 {artifact.get('filename', '成衣图')}",
            )

        await emit_progress("save", "正在保存至作品库…")
        await asyncio.to_thread(
            persist_artifacts_to_library,
            result["artifacts"],
            workflow=FABRIC_WEAVER_WORKFLOW,
            user_id=job.user_id,
            session_id=result["session_id"],
        )

        await emitter.emit(
            FABRIC_WEAVER_IMAGES_COMPLETE,
            {
                "workflow": FABRIC_WEAVER_WORKFLOW,
                "phase": "images",
                "session_id": result["session_id"],
            },
        )
        await emit_progress("done", "成衣效果图生成完成")
        await emitter.done(
            job.id,
            FABRIC_WEAVER_WORKFLOW,
            phase="images",
            session_id=result["session_id"],
        )
        if job.user_id:
            record_workflow_complete(
                job.user_id,
                workflow=FABRIC_WEAVER_WORKFLOW,
                job_id=job.id,
                status="success",
                session_id=result["session_id"],
                phase="images",
            )
    except Exception as exc:
        logger.error("Fabric weaver image generation error: %s", exc)
        logger.debug(traceback.format_exc())
        await emitter.emit(
            "error",
            {
                "workflow": FABRIC_WEAVER_WORKFLOW,
                "phase": "images",
                "message": str(exc),
            },
        )
        await emitter.done(job.id, FABRIC_WEAVER_WORKFLOW, phase="images", status="failed")
        if job.user_id:
            record_workflow_complete(
                job.user_id,
                workflow=FABRIC_WEAVER_WORKFLOW,
                job_id=job.id,
                status="failed",
                phase="images",
            )
    finally:
        await emitter.close()


async def run_fabric_weaver_pattern_variations(job: Job, data: dict) -> None:
    emitter = QueueEmitter(job.queue)
    session_id = data.get("session_id", str(uuid.uuid4()))
    design_direction = data.get("design_direction", "")
    recolor_fabric = data.get("recolor_fabric", False)
    fabric_color = data.get("fabric_color", "#C4A77D")
    fabric_pantone = data.get("fabric_pantone", "")
    image_model = data.get("image_model")
    images_payload = _normalize_images_payload(data)

    if not images_payload:
        await emitter.emit(
            "error",
            {
                "workflow": FABRIC_WEAVER_WORKFLOW,
                "phase": "pattern_variations",
                "message": "No image provided.",
            },
        )
        await emitter.done(
            job.id, FABRIC_WEAVER_WORKFLOW, phase="pattern_variations", status="failed"
        )
        await emitter.close()
        refund_workflow_job(job.user_id, job.id)
        return

    await emitter.emit(
        "log",
        {
            "workflow": FABRIC_WEAVER_WORKFLOW,
            "phase": "pattern_variations",
            "stage": "upload",
            "message": "正在解析面料 DNA 并规划花纹变体…",
        },
    )

    async def emit_progress(stage: str, message: str) -> None:
        await emitter.emit(
            "log",
            {
                "workflow": FABRIC_WEAVER_WORKFLOW,
                "phase": "pattern_variations",
                "stage": stage,
                "message": message,
            },
        )

    try:
        result = await run_pattern_variation_generation(
            images_payload,
            session_id,
            design_direction,
            recolor_fabric=recolor_fabric,
            fabric_color=fabric_color,
            fabric_pantone=fabric_pantone,
            image_model=image_model,
            emit_log=emit_progress,
        )

        text_parts = [result["fabric_dna"]]
        if result.get("variation_plan"):
            text_parts.append(f"---\n\n## 变体规划\n\n{result['variation_plan']}")
        await emitter.emit(
            "text_response",
            {
                "workflow": FABRIC_WEAVER_WORKFLOW,
                "phase": "pattern_variations",
                "author": "fabric_weaver_director",
                "text": "\n\n".join(text_parts),
                "is_final": True,
            },
        )

        for artifact in result["artifacts"]:
            await emitter.emit(
                "artifact",
                {
                    "workflow": FABRIC_WEAVER_WORKFLOW,
                    "phase": "pattern_variations",
                    **artifact,
                },
            )
            await emit_progress(
                "save",
                f"已生成 {artifact.get('filename', '花纹设计稿')}",
            )

        await emit_progress("save", "正在保存至作品库…")
        library_artifacts = result.get("reference_artifacts", []) + result["artifacts"]
        design_brief = result.get("design_direction") or design_direction.strip()
        if not design_brief and recolor_fabric:
            design_brief = f"布料换色 {fabric_color}"
        await asyncio.to_thread(
            persist_artifacts_to_library,
            library_artifacts,
            workflow=FABRIC_WEAVER_WORKFLOW,
            user_id=job.user_id,
            session_id=result["session_id"],
            design_brief=design_brief,
        )

        await emitter.emit(
            FABRIC_WEAVER_PATTERN_VARIATIONS_COMPLETE,
            {
                "workflow": FABRIC_WEAVER_WORKFLOW,
                "phase": "pattern_variations",
                "session_id": result["session_id"],
            },
        )
        await emit_progress("done", "花纹变体设计稿生成完成")
        await emitter.done(
            job.id,
            FABRIC_WEAVER_WORKFLOW,
            phase="pattern_variations",
            session_id=result["session_id"],
        )
        if job.user_id:
            record_workflow_complete(
                job.user_id,
                workflow=FABRIC_WEAVER_WORKFLOW,
                job_id=job.id,
                status="success",
                session_id=result["session_id"],
                phase="pattern_variations",
            )
    except Exception as exc:
        logger.error("Fabric pattern variation generation error: %s", exc)
        logger.debug(traceback.format_exc())
        await emitter.emit(
            "error",
            {
                "workflow": FABRIC_WEAVER_WORKFLOW,
                "phase": "pattern_variations",
                "message": str(exc),
            },
        )
        await emitter.done(
            job.id, FABRIC_WEAVER_WORKFLOW, phase="pattern_variations", status="failed"
        )
        if job.user_id:
            record_workflow_complete(
                job.user_id,
                workflow=FABRIC_WEAVER_WORKFLOW,
                job_id=job.id,
                status="failed",
                phase="pattern_variations",
            )
    finally:
        await emitter.close()


async def run_fabric_weaver_garment_cad(job: Job, data: dict) -> None:
    emitter = QueueEmitter(job.queue)
    session_id = data.get("session_id", str(uuid.uuid4()))
    user_requirement = data.get("user_requirement", "")
    feedback = data.get("feedback", "")
    current_prompt = data.get("current_prompt", "")
    image_model = data.get("image_model")
    images_payload = _normalize_images_payload(data) or []

    await emitter.emit(
        "log",
        {
            "workflow": FABRIC_WEAVER_WORKFLOW,
            "phase": "garment_cad",
            "stage": "upload",
            "message": "正在编译 CAD 制图需求…",
        },
    )

    async def emit_progress(stage: str, message: str) -> None:
        await emitter.emit(
            "log",
            {
                "workflow": FABRIC_WEAVER_WORKFLOW,
                "phase": "garment_cad",
                "stage": stage,
                "message": message,
            },
        )

    try:
        result = await run_garment_cad_generation(
            images_payload,
            session_id,
            user_requirement=user_requirement,
            feedback=feedback,
            current_prompt=current_prompt,
            image_model=image_model,
            emit_log=emit_progress,
        )

        await emitter.emit(
            "text_response",
            {
                "workflow": FABRIC_WEAVER_WORKFLOW,
                "phase": "garment_cad",
                "author": "garment_cad_director",
                "text": result["prompt_summary"],
                "compiled_prompt": result["compiled_prompt"],
                "negative_prompt": result["negative_prompt"],
                "is_final": True,
            },
        )

        for artifact in result["artifacts"]:
            await emitter.emit(
                "artifact",
                {
                    "workflow": FABRIC_WEAVER_WORKFLOW,
                    "phase": "garment_cad",
                    **artifact,
                },
            )
            await emit_progress(
                "save",
                f"已生成 {artifact.get('filename', '美工图')}",
            )

        await emit_progress("save", "正在保存至作品库…")
        library_artifacts = result.get("reference_artifacts", []) + result["artifacts"]
        design_brief = result.get("user_requirement") or user_requirement.strip()
        await asyncio.to_thread(
            persist_artifacts_to_library,
            library_artifacts,
            workflow=FABRIC_WEAVER_WORKFLOW,
            user_id=job.user_id,
            session_id=result["session_id"],
            design_brief=design_brief,
        )

        await emitter.emit(
            FABRIC_WEAVER_GARMENT_CAD_COMPLETE,
            {
                "workflow": FABRIC_WEAVER_WORKFLOW,
                "phase": "garment_cad",
                "session_id": result["session_id"],
                "compiled_prompt": result["compiled_prompt"],
            },
        )
        await emit_progress("done", "服装美工图生成完成")
        await emitter.done(
            job.id,
            FABRIC_WEAVER_WORKFLOW,
            phase="garment_cad",
            session_id=result["session_id"],
        )
        if job.user_id:
            record_workflow_complete(
                job.user_id,
                workflow=FABRIC_WEAVER_WORKFLOW,
                job_id=job.id,
                status="success",
                session_id=result["session_id"],
                phase="garment_cad",
            )
    except Exception as exc:
        logger.error("Garment CAD generation error: %s", exc)
        logger.debug(traceback.format_exc())
        await emitter.emit(
            "error",
            {
                "workflow": FABRIC_WEAVER_WORKFLOW,
                "phase": "garment_cad",
                "message": str(exc),
            },
        )
        await emitter.done(
            job.id, FABRIC_WEAVER_WORKFLOW, phase="garment_cad", status="failed"
        )
        if job.user_id:
            record_workflow_complete(
                job.user_id,
                workflow=FABRIC_WEAVER_WORKFLOW,
                job_id=job.id,
                status="failed",
                phase="garment_cad",
            )
    finally:
        await emitter.close()


def _sanitize_try_on_error(exc: Exception) -> str:
    message = str(exc).strip()
    lowered = message.lower()
    if "insufficient credit" in lowered or "402" in lowered:
        return "换装服务额度不足，请联系管理员。"
    if "timed out" in lowered or "timeout" in lowered:
        return "换装生成超时，请稍后重试。"
    if "replicate" in lowered and ("error" in lowered or "failed" in lowered):
        return "换装服务暂时不可用，请稍后重试。"
    return message or "换装生成失败，请稍后重试。"


async def run_fabric_weaver_try_on(job: Job, data: dict) -> None:
    from ai_fashion_house.web.workflow_guard import release_try_on_session, release_user_workflow

    emitter = QueueEmitter(job.queue)
    session_id = data.get("session_id", str(uuid.uuid4()))
    from_fabric = bool(data.get("from_fabric"))
    extra_constraints = data.get("extra_constraints", "")
    garment_description = data.get("garment_description", "")
    category = data.get("category", "upper_body")
    recolor_fabric = bool(data.get("recolor_fabric"))
    fabric_color = data.get("fabric_color", "#C4A77D")
    fabric_pantone = data.get("fabric_pantone", "")
    image_model = data.get("image_model")
    model_image = data.get("model_image")
    fabric_image = data.get("fabric_image")

    if not model_image or not fabric_image:
        await emitter.emit(
            "error",
            {
                "workflow": FABRIC_WEAVER_WORKFLOW,
                "phase": "try_on",
                "message": "Missing model_image or fabric_image.",
            },
        )
        await emitter.done(job.id, FABRIC_WEAVER_WORKFLOW, phase="try_on", status="failed")
        await emitter.close()
        refund_workflow_job(job.user_id, job.id)
        release_user_workflow(job.user_id, FABRIC_WEAVER_WORKFLOW, "try_on")
        release_try_on_session(session_id, job.id)
        return

    await emitter.emit(
        "log",
        {
            "workflow": FABRIC_WEAVER_WORKFLOW,
            "phase": "try_on",
            "stage": "upload",
            "message": "正在上传图片并生成换装效果图…",
        },
    )

    async def emit_progress(stage: str, message: str) -> None:
        await emitter.emit(
            "log",
            {
                "workflow": FABRIC_WEAVER_WORKFLOW,
                "phase": "try_on",
                "stage": stage,
                "message": message,
            },
        )

    try:
        result = await run_try_on_generation(
            model_image,
            fabric_image,
            session_id,
            from_fabric=from_fabric,
            extra_constraints=extra_constraints,
            garment_description=garment_description,
            category=category,
            recolor_fabric=recolor_fabric,
            fabric_color=fabric_color,
            fabric_pantone=fabric_pantone,
            image_model=image_model,
            emit_log=emit_progress,
        )

        for artifact in result["artifacts"]:
            await emitter.emit(
                "artifact",
                {"workflow": FABRIC_WEAVER_WORKFLOW, "phase": "try_on", **artifact},
            )
            await emit_progress(
                "save",
                f"已生成 {artifact.get('filename', '换装图')}",
            )

        await emit_progress("save", "正在保存至作品库…")
        await asyncio.to_thread(
            persist_artifacts_to_library,
            result["library_artifacts"],
            workflow=FABRIC_WEAVER_WORKFLOW,
            user_id=job.user_id,
            session_id=result["session_id"],
            design_brief=result.get("design_brief", ""),
        )

        await emitter.emit(
            FABRIC_WEAVER_TRY_ON_COMPLETE,
            {
                "workflow": FABRIC_WEAVER_WORKFLOW,
                "phase": "try_on",
                "session_id": result["session_id"],
            },
        )
        await emit_progress("done", "模特换装效果图生成完成")
        await emitter.done(
            job.id,
            FABRIC_WEAVER_WORKFLOW,
            phase="try_on",
            session_id=result["session_id"],
        )
        if job.user_id:
            record_workflow_complete(
                job.user_id,
                workflow=FABRIC_WEAVER_WORKFLOW,
                job_id=job.id,
                status="success",
                session_id=result["session_id"],
                phase="try_on",
            )
    except Exception as exc:
        logger.error("Fabric weaver try-on error: %s", exc)
        logger.debug(traceback.format_exc())
        await emitter.emit(
            "error",
            {
                "workflow": FABRIC_WEAVER_WORKFLOW,
                "phase": "try_on",
                "message": _sanitize_try_on_error(exc),
            },
        )
        await emitter.done(job.id, FABRIC_WEAVER_WORKFLOW, phase="try_on", status="failed")
        if job.user_id:
            record_workflow_complete(
                job.user_id,
                workflow=FABRIC_WEAVER_WORKFLOW,
                job_id=job.id,
                status="failed",
                phase="try_on",
            )
    finally:
        release_user_workflow(job.user_id, FABRIC_WEAVER_WORKFLOW, "try_on")
        release_try_on_session(session_id, job.id)
        await emitter.close()


async def run_fabric_weaver_video(job: Job, data: dict) -> None:
    emitter = QueueEmitter(job.queue)
    session_id = data.get("session_id")
    selected_image = data.get("selected_image")
    scene_description = data.get("scene_description", "")
    video_model = data.get("video_model")

    if not session_id:
        await emitter.emit(
            "error",
            {
                "workflow": FABRIC_WEAVER_WORKFLOW,
                "phase": "video",
                "message": "Missing session_id.",
            },
        )
        await emitter.done(job.id, FABRIC_WEAVER_WORKFLOW, phase="video", status="failed")
        await emitter.close()
        refund_workflow_job(job.user_id, job.id)
        return

    await emitter.emit(
        "log",
        {
            "workflow": FABRIC_WEAVER_WORKFLOW,
            "phase": "video",
            "stage": "generate",
            "message": "正在生成动态展示视频…",
        },
    )

    async def emit_video_progress(stage: str, message: str) -> None:
        await emitter.emit(
            "log",
            {
                "workflow": FABRIC_WEAVER_WORKFLOW,
                "phase": "video",
                "stage": stage,
                "message": message,
            },
        )

    try:
        result = await run_video_generation(
            session_id,
            int(selected_image),
            scene_description,
            video_model=video_model,
            emit_log=emit_video_progress,
        )
        source_filename = f"garment_image_{int(selected_image)}.png"
        source_item = find_library_image_by_session_and_filename(
            session_id, source_filename, user_id=job.user_id
        )
        source_image_id = source_item["id"] if source_item else ""
        saved_video = None

        for artifact in result["artifacts"]:
            await emitter.emit(
                "artifact",
                {"workflow": FABRIC_WEAVER_WORKFLOW, "phase": "video", **artifact},
            )
            saved_video = await asyncio.to_thread(
                persist_video_artifact_to_library,
                artifact,
                workflow=FABRIC_WEAVER_WORKFLOW,
                user_id=job.user_id,
                source_image_id=source_image_id,
                session_id=result["session_id"],
                scene_description=result.get("scene_description", scene_description),
            )
            await emit_video_progress("save", "视频已保存至作品库")

        await emit_video_progress("done", "动态展示视频生成完成")

        complete_data = {
            "workflow": FABRIC_WEAVER_WORKFLOW,
            "phase": "video",
            "session_id": result["session_id"],
            "selected_image": result["selected_image"],
            "library_video": saved_video,
            "source_image_id": source_image_id,
        }
        await emitter.emit(FABRIC_WEAVER_VIDEO_COMPLETE, complete_data)
        await emitter.done(
            job.id,
            FABRIC_WEAVER_WORKFLOW,
            **{k: v for k, v in complete_data.items() if k != "workflow"},
        )
        if job.user_id:
            record_workflow_complete(
                job.user_id,
                workflow=FABRIC_WEAVER_WORKFLOW,
                job_id=job.id,
                status="success",
                session_id=result["session_id"],
                phase="video",
                is_video=True,
            )
    except Exception as exc:
        logger.error("Fabric weaver video generation error: %s", exc)
        logger.debug(traceback.format_exc())
        await emitter.emit(
            "error",
            {
                "workflow": FABRIC_WEAVER_WORKFLOW,
                "phase": "video",
                "message": str(exc),
            },
        )
        await emitter.done(job.id, FABRIC_WEAVER_WORKFLOW, phase="video", status="failed")
        if job.user_id:
            record_workflow_complete(
                job.user_id,
                workflow=FABRIC_WEAVER_WORKFLOW,
                job_id=job.id,
                status="failed",
                phase="video",
            )
    finally:
        await emitter.close()


async def run_garment_three_view(job: Job, data: dict) -> None:
    emitter = QueueEmitter(job.queue)
    session_id = data.get("session_id", str(uuid.uuid4()))
    images_payload = _normalize_images_payload(data)

    if not images_payload:
        await emitter.emit(
            "error",
            {"workflow": "garment_three_view", "message": "No image provided."},
        )
        await emitter.done(job.id, "garment_three_view", status="failed")
        await emitter.close()
        return

    await emitter.emit(
        "log",
        {"workflow": "garment_three_view", "message": "正在生成服装三视图…"},
    )

    aspect_ratio = data.get("aspect_ratio", "")
    user_requirement = data.get("user_requirement", "")
    image_model = data.get("image_model")

    try:
        result = await run_three_view_generation(
            images_payload,
            session_id,
            aspect_ratio=aspect_ratio,
            user_requirement=user_requirement,
            image_model=image_model,
        )

        for artifact in result["artifacts"]:
            await emitter.emit(
                "artifact",
                {"workflow": "garment_three_view", **artifact},
            )

        persist_artifacts_to_library(
            result["artifacts"],
            workflow="garment_three_view",
            user_id=job.user_id,
            session_id=result["session_id"],
        )

        complete_data = {
            "workflow": "garment_three_view",
            "session_id": result["session_id"],
        }
        await emitter.emit("garment_three_view_complete", complete_data)
        await emitter.done(job.id, "garment_three_view", session_id=result["session_id"])
        if job.user_id:
            record_workflow_complete(
                job.user_id,
                workflow="garment_three_view",
                job_id=job.id,
                status="success",
                session_id=result["session_id"],
            )
    except Exception as exc:
        logger.error("Garment three-view generation error: %s", exc)
        logger.debug(traceback.format_exc())
        await emitter.emit(
            "error",
            {"workflow": "garment_three_view", "message": str(exc)},
        )
        await emitter.done(job.id, "garment_three_view", status="failed")
        if job.user_id:
            record_workflow_complete(
                job.user_id,
                workflow="garment_three_view",
                job_id=job.id,
                status="failed",
            )
    finally:
        await emitter.close()


async def run_library_video(job: Job, data: dict) -> None:
    emitter = QueueEmitter(job.queue)
    item_id = data.get("item_id")
    scene_description = data.get("scene_description", "")
    video_model = data.get("video_model")

    if not item_id:
        await emitter.emit(
            "error",
            {"workflow": "library_video", "message": "Missing item_id."},
        )
        await emitter.done(job.id, "library_video", status="failed")
        await emitter.close()
        refund_workflow_job(job.user_id, job.id)
        return

    await emitter.emit(
        "log",
        {"workflow": "library_video", "message": "正在从作品库图片生成动态视频…"},
    )

    try:
        item = get_library_item(item_id, user_id=job.user_id)
        result = await run_video_from_gcs_uri(
            item["gcs_uri"],
            scene_description,
            video_model=video_model,
        )
        saved_video = None

        for artifact in result["artifacts"]:
            artifact_payload = {
                "workflow": "library_video",
                "library_item_id": item_id,
                **artifact,
            }
            await emitter.emit("artifact", artifact_payload)
            saved_video = persist_video_artifact_to_library(
                artifact,
                workflow=item.get("workflow", "library_video"),
                user_id=job.user_id,
                source_image_id=item_id,
                session_id=item.get("session_id", ""),
                scene_description=result["scene_description"],
            )

        complete_data = {
            "workflow": "library_video",
            "library_item_id": item_id,
            "scene_description": result["scene_description"],
            "library_video": saved_video,
        }
        await emitter.emit("library_video_complete", complete_data)
        await emitter.done(
            job.id,
            "library_video",
            **{k: v for k, v in complete_data.items() if k != "workflow"},
        )
        if job.user_id:
            record_workflow_complete(
                job.user_id,
                workflow="library_video",
                job_id=job.id,
                status="success",
                session_id=item.get("session_id"),
                is_video=True,
            )
    except FileNotFoundError:
        await emitter.emit(
            "error",
            {"workflow": "library_video", "message": "作品库图片不存在或已被删除。"},
        )
        await emitter.done(job.id, "library_video", status="failed")
        if job.user_id:
            record_workflow_complete(
                job.user_id, workflow="library_video", job_id=job.id, status="failed"
            )
    except Exception as exc:
        logger.error("Library video generation error: %s", exc)
        logger.debug(traceback.format_exc())
        await emitter.emit(
            "error",
            {"workflow": "library_video", "message": str(exc)},
        )
        await emitter.done(job.id, "library_video", status="failed")
        if job.user_id:
            record_workflow_complete(
                job.user_id, workflow="library_video", job_id=job.id, status="failed"
            )
    finally:
        await emitter.close()
