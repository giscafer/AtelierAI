import asyncio
import logging
from typing import Any

from dotenv import load_dotenv, find_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field

from ai_fashion_house.utils.library import (
    RETENTION_DAYS,
    delete_library_item,
    get_library_item,
    list_library_items,
    read_library_item_content,
    update_library_item,
)
from ai_fashion_house.web.jobs import job_registry
from ai_fashion_house.web.sse import sse_event_generator
from ai_fashion_house.web.workflows import (
    run_fabric_weaver_images,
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
    prompt: str
    user_id: str | None = None
    session_id: str | None = None


class ImagePayload(BaseModel):
    data: str
    mime_type: str = "image/jpeg"


class FabricWeaverImagesBody(BaseModel):
    images: list[ImagePayload]
    session_id: str | None = None
    extra_constraints: str = ""
    include_grid: bool = True


class FabricWeaverVideoBody(BaseModel):
    session_id: str
    selected_image: int
    scene_description: str = ""


class GarmentThreeViewBody(BaseModel):
    images: list[ImagePayload]
    session_id: str | None = None
    aspect_ratio: str = ""


class LibraryVideoBody(BaseModel):
    item_id: str
    scene_description: str = ""


class LibraryItemUpdate(BaseModel):
    caption: str | None = None
    notes: str | None = Field(default=None, max_length=500)
    favorite: bool | None = None


def _job_response(job, *, phase: str | None = None) -> JobStartResponse:
    return JobStartResponse(
        job_id=job.id,
        stream_url=f"/api/jobs/{job.id}/events",
        workflow=job.workflow,
        phase=phase,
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


def _images_to_dict(body: FabricWeaverImagesBody | GarmentThreeViewBody) -> dict[str, Any]:
    return {
        "images": [img.model_dump() for img in body.images],
        "session_id": body.session_id,
        **(
            {
                "extra_constraints": body.extra_constraints,
                "include_grid": body.include_grid,
            }
            if isinstance(body, FabricWeaverImagesBody)
            else {"aspect_ratio": body.aspect_ratio}
        ),
    }


@api.get("/")
async def root() -> dict[str, str]:
    return {"message": "Atelier AI API is running!"}


@api.get("/library")
async def get_library(
    days: int = Query(default=RETENTION_DAYS, ge=1, le=90),
    workflow: str | None = None,
    favorites_only: bool = False,
    search: str | None = None,
) -> dict:
    try:
        items = list_library_items(
            days=days,
            workflow=workflow,
            favorites_only=favorites_only,
            search=search,
        )
    except ValueError as exc:
        return {"items": [], "retention_days": days, "error": str(exc)}
    return {"items": items, "retention_days": days}


@api.get("/library/items/{item_id:path}/content")
async def get_library_item_content(item_id: str) -> Response:
    try:
        data, mime_type = read_library_item_content(item_id)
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
async def get_library_item_endpoint(item_id: str) -> dict:
    try:
        return get_library_item(item_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@api.patch("/library/items/{item_id:path}")
async def patch_library_item(item_id: str, body: LibraryItemUpdate) -> dict:
    try:
        return update_library_item(
            item_id,
            caption=body.caption,
            notes=body.notes,
            favorite=body.favorite,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@api.delete("/library/items/{item_id:path}")
async def remove_library_item(item_id: str) -> dict:
    try:
        delete_library_item(item_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"deleted": True, "id": item_id}


@api.post("/workflows/start-design", status_code=202, response_model=JobStartResponse)
async def workflow_start_design(body: StartDesignBody) -> JobStartResponse:
    job = job_registry.create_job("start_design")
    payload = body.model_dump(exclude_none=True)
    _start_background_job(job, run_start_design(job, payload))
    return _job_response(job)


@api.post("/workflows/fabric-weaver/images", status_code=202, response_model=JobStartResponse)
async def workflow_fabric_weaver_images(body: FabricWeaverImagesBody) -> JobStartResponse:
    job = job_registry.create_job("fabric_weaver")
    _start_background_job(job, run_fabric_weaver_images(job, _images_to_dict(body)))
    return _job_response(job, phase="images")


@api.post("/workflows/lace-visual/images", status_code=202, response_model=JobStartResponse)
async def workflow_lace_visual_images_alias(body: FabricWeaverImagesBody) -> JobStartResponse:
    return await workflow_fabric_weaver_images(body)


@api.post("/workflows/fabric-weaver/video", status_code=202, response_model=JobStartResponse)
async def workflow_fabric_weaver_video(body: FabricWeaverVideoBody) -> JobStartResponse:
    job = job_registry.create_job("fabric_weaver")
    _start_background_job(job, run_fabric_weaver_video(job, body.model_dump()))
    return _job_response(job, phase="video")


@api.post("/workflows/lace-visual/video", status_code=202, response_model=JobStartResponse)
async def workflow_lace_visual_video_alias(body: FabricWeaverVideoBody) -> JobStartResponse:
    return await workflow_fabric_weaver_video(body)


@api.post("/workflows/garment-three-view", status_code=202, response_model=JobStartResponse)
async def workflow_garment_three_view(body: GarmentThreeViewBody) -> JobStartResponse:
    job = job_registry.create_job("garment_three_view")
    _start_background_job(job, run_garment_three_view(job, _images_to_dict(body)))
    return _job_response(job)


@api.post("/workflows/library/video", status_code=202, response_model=JobStartResponse)
async def workflow_library_video(body: LibraryVideoBody) -> JobStartResponse:
    job = job_registry.create_job("library_video")
    _start_background_job(job, run_library_video(job, body.model_dump()))
    return _job_response(job)


@api.get("/jobs/{job_id}")
async def get_job_status(job_id: str) -> dict:
    job = job_registry.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return {
        "job_id": job.id,
        "status": job.status,
        "workflow": job.workflow,
        "created_at": job.created_at.isoformat(),
    }


@api.delete("/jobs/{job_id}")
async def cancel_job(job_id: str) -> dict:
    cancelled = await job_registry.cancel_job(job_id)
    if not cancelled:
        raise HTTPException(status_code=404, detail="Job not found")
    return {"job_id": job_id, "status": "cancelled"}


@api.get("/jobs/{job_id}/events")
async def stream_job_events(job_id: str) -> StreamingResponse:
    job = job_registry.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    return StreamingResponse(
        sse_event_generator(job),
        media_type="text/event-stream; charset=utf-8",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
