import asyncio
import logging
from typing import Annotated, Any

from dotenv import load_dotenv, find_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field, field_validator, model_validator, model_validator

from ai_fashion_house.agents.fabric_weaver_agent.display_scenes import (
    DEFAULT_DISPLAY_SCENE,
    DISPLAY_SCENES,
    normalize_display_scene,
)
from ai_fashion_house.config.media_models import (
    get_video_model,
    media_models_catalog,
    validate_image_model_for_request,
)
from ai_fashion_house.services.audit_usage import record_library_event, record_workflow_start
from ai_fashion_house.utils.library import (
    RETENTION_DAYS,
    delete_library_item,
    get_library_item,
    list_library_items,
    read_library_item_content,
    update_library_item,
    verify_library_content_access,
)
from ai_fashion_house.db.store import get_store, hash_ip
from ai_fashion_house.web.admin import admin_router
from ai_fashion_house.web.auth import AuthUser, get_current_user, get_optional_user
from ai_fashion_house.web.auth_routes import auth_router
from ai_fashion_house.web.billing import billing_router
from ai_fashion_house.web.feedback import feedback_router
from ai_fashion_house.web.jobs import job_registry
from ai_fashion_house.web.sse import format_sse_event, sse_event_generator
from ai_fashion_house.web.workflows import (
    run_fabric_weaver_images,
    run_fabric_weaver_pattern_variations,
    run_fabric_weaver_garment_cad,
    run_fabric_weaver_try_on,
    run_fabric_weaver_video,
    run_garment_three_view,
    run_library_video,
    run_start_design,
)

load_dotenv(find_dotenv())

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("AI-Fashion-API")

api = FastAPI(root_path="/api", lifespan=lambda app: lifespan(app))
api.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

api.include_router(auth_router)
api.include_router(admin_router)
api.include_router(feedback_router)
api.include_router(billing_router)


async def lifespan(app: FastAPI):
    logger.info("Starting Atelier AI API")
    yield
    logger.info("Shutting down Atelier AI API")


class JobStartResponse(BaseModel):
    job_id: str
    stream_url: str
    workflow: str
    phase: str | None = None


class StartDesignBody(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=1000)
    session_id: str | None = None
    image_model: str | None = None


class ImagePayload(BaseModel):
    data: str
    mime_type: str = "image/jpeg"


class FabricWeaverImagesBody(BaseModel):
    images: list[ImagePayload]
    session_id: str | None = None
    extra_constraints: str = ""
    include_grid: bool = True
    recolor_fabric: bool = False
    fabric_color: str = "#C4A77D"
    fabric_pantone: str = ""
    display_scene: str = DEFAULT_DISPLAY_SCENE
    image_model: str | None = None

    @field_validator("fabric_color")
    @classmethod
    def validate_fabric_color(cls, value: str) -> str:
        normalized = value.strip().upper()
        if not normalized.startswith("#"):
            normalized = f"#{normalized}"
        if len(normalized) != 7 or not all(c in "0123456789ABCDEF" for c in normalized[1:]):
            raise ValueError("fabric_color must be a valid hex color (e.g. #C4A77D)")
        return normalized

    @field_validator("display_scene")
    @classmethod
    def validate_display_scene(cls, value: str) -> str:
        normalized = normalize_display_scene(value)
        if value.strip() and value.strip() not in DISPLAY_SCENES:
            raise ValueError(
                f"display_scene must be one of: {', '.join(DISPLAY_SCENES)}"
            )
        return normalized


class FabricWeaverVideoBody(BaseModel):
    session_id: str
    selected_image: int
    scene_description: str = ""
    video_model: str | None = None


class FabricWeaverTryOnBody(BaseModel):
    model_image: ImagePayload
    fabric_image: ImagePayload
    from_fabric: bool = False
    session_id: str | None = None
    extra_constraints: str = ""
    garment_description: str = ""
    category: str = "upper_body"
    recolor_fabric: bool = False
    fabric_color: str = "#C4A77D"
    fabric_pantone: str = ""
    image_model: str | None = None

    @field_validator("fabric_color")
    @classmethod
    def validate_try_on_fabric_color(cls, value: str) -> str:
        normalized = value.strip().upper()
        if not normalized.startswith("#"):
            normalized = f"#{normalized}"
        if len(normalized) != 7 or not all(c in "0123456789ABCDEF" for c in normalized[1:]):
            raise ValueError("fabric_color must be a valid hex color (e.g. #C4A77D)")
        return normalized

    @field_validator("category")
    @classmethod
    def validate_try_on_category(cls, value: str) -> str:
        allowed = {"upper_body", "lower_body", "dresses"}
        if value not in allowed:
            raise ValueError(f"category must be one of: {', '.join(sorted(allowed))}")
        return value

    @model_validator(mode="after")
    def validate_try_on_mode_fields(self) -> "FabricWeaverTryOnBody":
        if self.from_fabric:
            if not self.extra_constraints.strip():
                raise ValueError("勾选布料生成图时，请填写成衣廓形描述。")
        elif not self.garment_description.strip():
            raise ValueError("请填写服装描述。")
        return self


class PatternDesignLayersBody(BaseModel):
    lock: str = Field(default="", max_length=300)
    replace: str = Field(default="", max_length=300)
    preserve: str = Field(default="", max_length=300)
    prohibitions: str = Field(default="", max_length=300)


class FabricPatternVariationsBody(BaseModel):
    images: list[ImagePayload]
    session_id: str | None = None
    design_direction: str = ""
    design_layers: PatternDesignLayersBody | None = None
    recolor_fabric: bool = False
    fabric_color: str = "#C4A77D"
    fabric_pantone: str = ""
    image_model: str | None = None

    @field_validator("fabric_color")
    @classmethod
    def validate_pattern_fabric_color(cls, value: str) -> str:
        normalized = value.strip().upper()
        if not normalized.startswith("#"):
            normalized = f"#{normalized}"
        if len(normalized) != 7 or not all(c in "0123456789ABCDEF" for c in normalized[1:]):
            raise ValueError("fabric_color must be a valid hex color (e.g. #C4A77D)")
        return normalized

    @model_validator(mode="after")
    def validate_design_direction(self) -> "FabricPatternVariationsBody":
        from ai_fashion_house.agents.fabric_weaver_agent.prompts import (
            assemble_pattern_design_direction,
            has_pattern_design_content,
        )

        layers = self.design_layers
        has_content = has_pattern_design_content(
            layer_lock=layers.lock if layers else "",
            layer_replace=layers.replace if layers else "",
            layer_preserve=layers.preserve if layers else "",
            layer_prohibitions=layers.prohibitions if layers else "",
            legacy_design_direction=self.design_direction,
        )
        if not self.recolor_fabric and not has_content:
            raise ValueError("请填写设计方向。")
        resolved = assemble_pattern_design_direction(
            layer_lock=layers.lock if layers else "",
            layer_replace=layers.replace if layers else "",
            layer_preserve=layers.preserve if layers else "",
            layer_prohibitions=layers.prohibitions if layers else "",
            legacy_design_direction=self.design_direction,
        )
        if resolved:
            self.design_direction = resolved
        return self


class FabricGarmentCadBody(BaseModel):
    images: list[ImagePayload] = Field(default_factory=list)
    session_id: str | None = None
    user_requirement: str = Field(default="", max_length=2000)
    feedback: str = Field(default="", max_length=1000)
    current_prompt: str = Field(default="", max_length=4000)
    image_model: str | None = None

    @model_validator(mode="after")
    def validate_garment_cad_request(self) -> "FabricGarmentCadBody":
        is_iteration = bool(self.feedback.strip())
        if is_iteration:
            if not self.current_prompt.strip():
                raise ValueError("迭代修改需要提供当前 Prompt。")
        elif not self.user_requirement.strip():
            raise ValueError("请填写制图需求。")
        return self


class GarmentThreeViewBody(BaseModel):
    images: list[ImagePayload]
    session_id: str | None = None
    aspect_ratio: str = ""
    user_requirement: str = ""
    image_model: str | None = None


class LibraryVideoBody(BaseModel):
    item_id: str
    scene_description: str = ""
    video_model: str | None = None


class LibraryItemUpdate(BaseModel):
    caption: str | None = None
    notes: str | None = Field(default=None, max_length=500)
    favorite: bool | None = None
    public: bool | None = None


def _job_response(job, *, phase: str | None = None) -> JobStartResponse:
    return JobStartResponse(
        job_id=job.id,
        stream_url=f"/api/jobs/{job.id}/events",
        workflow=job.workflow,
        phase=phase,
    )


def _job_json_response(job, *, phase: str | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=202,
        content=_job_response(job, phase=phase).model_dump(),
    )


def _wants_sse_stream(request: Request) -> bool:
    return "text/event-stream" in request.headers.get("accept", "")


def _sse_stream_headers() -> dict[str, str]:
    return {
        "Cache-Control": "no-cache",
        "Connection": "keep-alive",
        "X-Accel-Buffering": "no",
    }


def _sse_streaming_response(job, *, phase: str | None = None) -> StreamingResponse:
    """Stream workflow events on the same connection as job creation (avoids multi-instance 404)."""

    async def combined():
        yield format_sse_event(
            "job_started",
            {
                "job_id": job.id,
                "workflow": job.workflow,
                "phase": phase,
                "stream_url": f"/api/jobs/{job.id}/events",
            },
        )
        async for chunk in sse_event_generator(job):
            yield chunk

    return StreamingResponse(
        combined(),
        media_type="text/event-stream; charset=utf-8",
        headers=_sse_stream_headers(),
    )


async def _cleanup_job_later(job_id: str, delay: float = 600.0) -> None:
    await asyncio.sleep(delay)
    job_registry.remove_job(job_id)


def _start_background_job(job, coro) -> None:
    async def _runner() -> None:
        try:
            await coro
        except asyncio.CancelledError:
            logger.info("Job %s cancelled", job.id)
            job.status = "cancelled"
        except Exception as exc:
            logger.error("Job %s failed: %s", job.id, exc)
            job.status = "failed"
        finally:
            asyncio.create_task(_cleanup_job_later(job.id))

    job.task = asyncio.create_task(_runner())


def _validate_image_model_key(
    model_key: str | None,
    *,
    has_references: bool,
) -> None:
    if not model_key:
        return
    try:
        validate_image_model_for_request(model_key, has_references=has_references)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _validate_video_model_key(model_key: str | None) -> None:
    if not model_key:
        return
    try:
        get_video_model(model_key)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _images_to_dict(body: FabricWeaverImagesBody | GarmentThreeViewBody) -> dict[str, Any]:
    has_references = bool(body.images)
    _validate_image_model_key(body.image_model, has_references=has_references)
    return {
        "images": [img.model_dump() for img in body.images],
        "session_id": body.session_id,
        "image_model": body.image_model,
        **(
            {
                "extra_constraints": body.extra_constraints,
                "include_grid": body.include_grid,
                "recolor_fabric": body.recolor_fabric,
                "fabric_color": body.fabric_color,
                "fabric_pantone": body.fabric_pantone,
                "display_scene": body.display_scene,
            }
            if isinstance(body, FabricWeaverImagesBody)
            else {"aspect_ratio": body.aspect_ratio, "user_requirement": body.user_requirement}
        ),
    }


def _pattern_variations_to_dict(body: FabricPatternVariationsBody) -> dict[str, Any]:
    _validate_image_model_key(body.image_model, has_references=bool(body.images))
    payload: dict[str, Any] = {
        "images": [img.model_dump() for img in body.images],
        "session_id": body.session_id,
        "design_direction": body.design_direction,
        "recolor_fabric": body.recolor_fabric,
        "fabric_color": body.fabric_color,
        "fabric_pantone": body.fabric_pantone,
        "image_model": body.image_model,
    }
    if body.design_layers is not None:
        payload["design_layers"] = body.design_layers.model_dump()
    return payload


def _garment_cad_to_dict(body: FabricGarmentCadBody) -> dict[str, Any]:
    _validate_image_model_key(body.image_model, has_references=bool(body.images))
    return {
        "images": [img.model_dump() for img in body.images],
        "session_id": body.session_id,
        "user_requirement": body.user_requirement,
        "feedback": body.feedback,
        "current_prompt": body.current_prompt,
        "image_model": body.image_model,
    }


def _try_on_to_dict(body: FabricWeaverTryOnBody) -> dict[str, Any]:
    if body.from_fabric:
        _validate_image_model_key(body.image_model, has_references=True)
    return {
        "model_image": body.model_image.model_dump(),
        "fabric_image": body.fabric_image.model_dump(),
        "from_fabric": body.from_fabric,
        "session_id": body.session_id,
        "extra_constraints": body.extra_constraints,
        "garment_description": body.garment_description,
        "category": body.category,
        "recolor_fabric": body.recolor_fabric,
        "fabric_color": body.fabric_color,
        "fabric_pantone": body.fabric_pantone,
        "image_model": body.image_model,
    }


def _client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client:
        return request.client.host
    return None


def _assert_job_owner(job, user: AuthUser) -> None:
    if job.user_id and job.user_id != user.uid:
        raise HTTPException(status_code=403, detail="Job access denied")


def _assert_video_workflow_allowed(user: AuthUser, *, workflow: str, phase: str | None) -> None:
    if phase != "video" and workflow != "library_video":
        return
    from ai_fashion_house.services.billing import VideoNotAllowedError, assert_video_workflow_allowed

    try:
        assert_video_workflow_allowed(user.uid)
    except VideoNotAllowedError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


def _assert_workflow_billing(
    user: AuthUser,
    *,
    workflow: str,
    phase: str | None,
    try_on_from_fabric: bool | None = None,
) -> None:
    _assert_video_workflow_allowed(user, workflow=workflow, phase=phase)
    from ai_fashion_house.services.billing import InsufficientCreditsError, assert_sufficient_credits

    try:
        assert_sufficient_credits(
            user.uid,
            workflow=workflow,
            phase=phase,
            try_on_from_fabric=try_on_from_fabric,
        )
    except InsufficientCreditsError as exc:
        raise HTTPException(status_code=402, detail=str(exc)) from exc


def _workflow_needs_run_guard(workflow: str, phase: str | None) -> bool:
    """Paid / long-running phases that must not be started twice."""
    return workflow == "fabric_weaver" and phase == "try_on"


def _start_workflow_job(
    user: AuthUser,
    request: Request,
    *,
    workflow: str,
    phase: str | None,
    session_id: str | None,
    payload: dict[str, Any],
    coro_factory,
) -> JobStartResponse | StreamingResponse:
    from ai_fashion_house.web.workflow_guard import (
        WorkflowInProgressError,
        release_try_on_session,
        release_user_workflow,
        try_acquire_try_on_session,
        try_acquire_user_workflow,
    )

    try_on_from_fabric = (
        bool(payload.get("from_fabric"))
        if workflow == "fabric_weaver" and phase == "try_on"
        else None
    )

    _assert_workflow_billing(
        user,
        workflow=workflow,
        phase=phase,
        try_on_from_fabric=try_on_from_fabric,
    )

    effective_session_id = session_id or payload.get("session_id")

    guarded = _workflow_needs_run_guard(workflow, phase)

    try:
        if guarded:
            try_acquire_user_workflow(user.uid, workflow, phase)
    except WorkflowInProgressError as exc:
        raise HTTPException(status_code=409, detail=exc.message) from exc

    job = job_registry.create_job(workflow, user_id=user.uid, phase=phase)

    try:
        if guarded and effective_session_id:
            try_acquire_try_on_session(effective_session_id, job.id)
    except WorkflowInProgressError as exc:
        job_registry.remove_job(job.id)
        if guarded:
            release_user_workflow(user.uid, workflow, phase)
        raise HTTPException(status_code=409, detail=exc.message) from exc

    from ai_fashion_house.services.billing import InsufficientCreditsError, charge_workflow_credits

    try:
        charge_workflow_credits(
            user.uid,
            workflow=workflow,
            phase=phase,
            job_id=job.id,
            try_on_from_fabric=try_on_from_fabric,
        )
    except InsufficientCreditsError as exc:
        job_registry.remove_job(job.id)
        if guarded:
            release_user_workflow(user.uid, workflow, phase)
            if effective_session_id:
                release_try_on_session(effective_session_id, job.id)
        raise HTTPException(status_code=402, detail=str(exc)) from exc

    payload["user_id"] = user.uid
    _start_background_job(job, coro_factory(job, payload))
    record_workflow_start(
        user,
        workflow=workflow,
        job_id=job.id,
        session_id=session_id,
        phase=phase,
        ip_hash=hash_ip(_client_ip(request)),
    )
    if _wants_sse_stream(request):
        return _sse_streaming_response(job, phase=phase)
    return _job_json_response(job, phase=phase)


@api.get("/")
async def root() -> dict[str, str]:
    return {"message": "Atelier AI API is running!"}


@api.get("/auth/me")
async def auth_me(user: Annotated[AuthUser, Depends(get_current_user)]) -> dict:
    return {
        "uid": user.uid,
        "email": user.email,
        "display_name": user.display_name,
        "role": user.role,
        "status": user.status,
    }


def _library_read_user_id(user: AuthUser) -> str | None:
    """Super admins may read any library item; others are scoped to their uid."""
    return None if user.is_super_admin else user.uid


def _enrich_library_owner_profiles(items: list[dict]) -> list[dict]:
    store = get_store()
    cache: dict[str, str | None] = {}
    for item in items:
        uid = item.get("owner_user_id")
        if not uid:
            continue
        if uid not in cache:
            profile = store.get_user(uid)
            cache[uid] = profile.email if profile else uid
        item["owner_email"] = cache[uid]
    return items


@api.get("/library")
async def get_library(
    user: Annotated[AuthUser, Depends(get_current_user)],
    days: int = Query(default=RETENTION_DAYS, ge=1, le=90),
    workflow: str | None = None,
    favorites_only: bool = False,
    search: str | None = None,
    user_id: str | None = None,
    all_users: bool = False,
    scope: str | None = None,
) -> dict:
    if scope == "public":
        try:
            items = list_library_items(
                public_only=True,
                workflow=workflow,
                favorites_only=favorites_only,
                search=search,
            )
            items = _enrich_library_owner_profiles(items)
        except ValueError as exc:
            return {"items": [], "retention_days": None, "error": str(exc), "scope": "public"}
        return {"items": items, "retention_days": None, "scope": "public"}

    list_all_users = False
    target_user_id = user.uid

    if all_users or (user_id and user_id != user.uid):
        if not user.is_super_admin:
            raise HTTPException(status_code=403, detail="Super admin access required")
        if all_users:
            list_all_users = True
            target_user_id = None
        elif user_id:
            target_user_id = user_id

    try:
        items = list_library_items(
            user_id=target_user_id,
            all_users=list_all_users,
            days=days,
            workflow=workflow,
            favorites_only=favorites_only,
            search=search,
        )
        if list_all_users or (target_user_id and target_user_id != user.uid):
            items = _enrich_library_owner_profiles(items)
    except ValueError as exc:
        return {"items": [], "retention_days": days, "error": str(exc)}

    result_scope = "all_users" if list_all_users else ("user" if target_user_id != user.uid else "mine")
    return {"items": items, "retention_days": days, "scope": result_scope}


@api.get("/library/items/{item_id:path}/content")
async def get_library_item_content(
    item_id: str,
    access: Annotated[str | None, Query()] = None,
    user: Annotated[AuthUser | None, Depends(get_optional_user)] = None,
) -> Response:
    if user:
        if not user.is_active:
            raise HTTPException(status_code=403, detail="Account suspended")
        user_id = _library_read_user_id(user)
    elif access and verify_library_content_access(item_id, access):
        user_id = None
    else:
        raise HTTPException(status_code=401, detail="Authentication required")

    try:
        data, mime_type = read_library_item_content(item_id, user_id=user_id)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Response(
        content=data,
        media_type=mime_type,
        headers={"Cache-Control": "private, max-age=3600"},
    )


@api.get("/library/items/{item_id:path}")
async def get_library_item_endpoint(
    item_id: str,
    user: Annotated[AuthUser, Depends(get_current_user)],
) -> dict:
    try:
        item = get_library_item(item_id, user_id=_library_read_user_id(user))
        if item.get("owner_user_id") and item["owner_user_id"] != user.uid:
            enriched = _enrich_library_owner_profiles([item])
            return enriched[0]
        return item
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@api.patch("/library/items/{item_id:path}")
async def patch_library_item(
    item_id: str,
    body: LibraryItemUpdate,
    user: Annotated[AuthUser, Depends(get_current_user)],
    request: Request,
) -> dict:
    if body.public is not None and not user.is_admin:
        raise HTTPException(status_code=403, detail="Admin access required to publish library items")
    try:
        item = update_library_item(
            item_id,
            user_id=user.uid,
            caption=body.caption,
            notes=body.notes,
            favorite=body.favorite,
            public=body.public,
        )
        record_library_event(
            user, "library.meta_update", item_id=item_id, ip_hash=hash_ip(_client_ip(request))
        )
        return item
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@api.delete("/library/items/{item_id:path}")
async def remove_library_item(
    item_id: str,
    user: Annotated[AuthUser, Depends(get_current_user)],
    request: Request,
) -> dict:
    try:
        delete_library_item(item_id, user_id=user.uid)
        record_library_event(
            user, "library.delete", item_id=item_id, ip_hash=hash_ip(_client_ip(request))
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"deleted": True, "id": item_id}


@api.get("/media-models")
async def get_media_models() -> dict[str, Any]:
    """Return fal.ai image/video model catalog for UI selectors."""
    return media_models_catalog()


@api.post("/workflows/start-design", response_model=None)
async def workflow_start_design(
    body: StartDesignBody,
    user: Annotated[AuthUser, Depends(get_current_user)],
    request: Request,
) -> Response:
    _validate_image_model_key(body.image_model, has_references=False)
    payload = body.model_dump(exclude_none=True)
    return _start_workflow_job(
        user,
        request,
        workflow="start_design",
        phase=None,
        session_id=body.session_id,
        payload=payload,
        coro_factory=run_start_design,
    )


@api.post("/workflows/fabric-weaver/images", response_model=None)
async def workflow_fabric_weaver_images(
    body: FabricWeaverImagesBody,
    user: Annotated[AuthUser, Depends(get_current_user)],
    request: Request,
) -> Response:
    payload = _images_to_dict(body)
    return _start_workflow_job(
        user,
        request,
        workflow="fabric_weaver",
        phase="images",
        session_id=body.session_id,
        payload=payload,
        coro_factory=run_fabric_weaver_images,
    )


@api.post("/workflows/lace-visual/images", response_model=None)
async def workflow_lace_visual_images_alias(
    body: FabricWeaverImagesBody,
    user: Annotated[AuthUser, Depends(get_current_user)],
    request: Request,
) -> Response:
    return await workflow_fabric_weaver_images(body, user, request)


@api.post("/workflows/fabric-weaver/pattern-variations", response_model=None)
async def workflow_fabric_weaver_pattern_variations(
    body: FabricPatternVariationsBody,
    user: Annotated[AuthUser, Depends(get_current_user)],
    request: Request,
) -> Response:
    payload = _pattern_variations_to_dict(body)
    return _start_workflow_job(
        user,
        request,
        workflow="fabric_weaver",
        phase="pattern_variations",
        session_id=body.session_id,
        payload=payload,
        coro_factory=run_fabric_weaver_pattern_variations,
    )


@api.post("/workflows/fabric-weaver/garment-cad", response_model=None)
async def workflow_fabric_weaver_garment_cad(
    body: FabricGarmentCadBody,
    user: Annotated[AuthUser, Depends(get_current_user)],
    request: Request,
) -> Response:
    payload = _garment_cad_to_dict(body)
    return _start_workflow_job(
        user,
        request,
        workflow="fabric_weaver",
        phase="garment_cad",
        session_id=body.session_id,
        payload=payload,
        coro_factory=run_fabric_weaver_garment_cad,
    )


@api.post("/workflows/fabric-weaver/try-on", response_model=None)
async def workflow_fabric_weaver_try_on(
    body: FabricWeaverTryOnBody,
    user: Annotated[AuthUser, Depends(get_current_user)],
    request: Request,
) -> Response:
    payload = _try_on_to_dict(body)
    return _start_workflow_job(
        user,
        request,
        workflow="fabric_weaver",
        phase="try_on",
        session_id=body.session_id,
        payload=payload,
        coro_factory=run_fabric_weaver_try_on,
    )


@api.post("/workflows/fabric-weaver/video", response_model=None)
async def workflow_fabric_weaver_video(
    body: FabricWeaverVideoBody,
    user: Annotated[AuthUser, Depends(get_current_user)],
    request: Request,
) -> Response:
    _validate_video_model_key(body.video_model)
    payload = body.model_dump()
    return _start_workflow_job(
        user,
        request,
        workflow="fabric_weaver",
        phase="video",
        session_id=body.session_id,
        payload=payload,
        coro_factory=run_fabric_weaver_video,
    )


@api.post("/workflows/lace-visual/video", response_model=None)
async def workflow_lace_visual_video_alias(
    body: FabricWeaverVideoBody,
    user: Annotated[AuthUser, Depends(get_current_user)],
    request: Request,
) -> Response:
    return await workflow_fabric_weaver_video(body, user, request)


@api.post("/workflows/garment-three-view", response_model=None)
async def workflow_garment_three_view(
    body: GarmentThreeViewBody,
    user: Annotated[AuthUser, Depends(get_current_user)],
    request: Request,
) -> Response:
    payload = _images_to_dict(body)
    return _start_workflow_job(
        user,
        request,
        workflow="garment_three_view",
        phase=None,
        session_id=body.session_id,
        payload=payload,
        coro_factory=run_garment_three_view,
    )


@api.post("/workflows/library/video", response_model=None)
async def workflow_library_video(
    body: LibraryVideoBody,
    user: Annotated[AuthUser, Depends(get_current_user)],
    request: Request,
) -> Response:
    _validate_video_model_key(body.video_model)
    payload = body.model_dump()
    return _start_workflow_job(
        user,
        request,
        workflow="library_video",
        phase="video",
        session_id=None,
        payload=payload,
        coro_factory=run_library_video,
    )


@api.get("/jobs/{job_id}")
async def get_job_status(
    job_id: str,
    user: Annotated[AuthUser, Depends(get_current_user)],
) -> dict:
    job = job_registry.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    _assert_job_owner(job, user)
    return {
        "job_id": job.id,
        "status": job.status,
        "workflow": job.workflow,
        "created_at": job.created_at.isoformat(),
    }


@api.delete("/jobs/{job_id}")
async def cancel_job(
    job_id: str,
    user: Annotated[AuthUser, Depends(get_current_user)],
) -> dict:
    job = job_registry.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    _assert_job_owner(job, user)
    cancelled = await job_registry.cancel_job(job_id)
    if not cancelled:
        raise HTTPException(status_code=404, detail="Job not found")
    return {"job_id": job_id, "status": "cancelled"}


@api.get("/jobs/{job_id}/events")
async def stream_job_events(
    job_id: str,
    user: Annotated[AuthUser, Depends(get_current_user)],
) -> StreamingResponse:
    job = job_registry.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    _assert_job_owner(job, user)

    return StreamingResponse(
        sse_event_generator(job),
        media_type="text/event-stream; charset=utf-8",
        headers=_sse_stream_headers(),
    )
