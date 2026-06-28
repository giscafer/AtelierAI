import base64
import logging
import os
import traceback
import uuid

from dotenv import load_dotenv, find_dotenv
from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field
from google.adk.agents import BaseAgent
from google.adk.runners import InMemoryRunner
from google.adk.events.event import Event as ADKEvent
from google.genai import types
from ai_fashion_house.agents.garment_three_view_agent.workflow import run_three_view_generation
from ai_fashion_house.agents.fabric_weaver_agent.workflow import (
    run_garment_generation,
    run_video_from_gcs_uri,
    run_video_generation,
)
from ai_fashion_house.constants.workflows import (
    FABRIC_WEAVER_IMAGES_COMPLETE,
    FABRIC_WEAVER_IMAGES_COMPLETE_LEGACY,
    FABRIC_WEAVER_VIDEO_COMPLETE,
    FABRIC_WEAVER_VIDEO_COMPLETE_LEGACY,
    FABRIC_WEAVER_WORKFLOW,
    FABRIC_WEAVER_WS_START,
    FABRIC_WEAVER_WS_START_LEGACY,
    FABRIC_WEAVER_WS_VIDEO,
    FABRIC_WEAVER_WS_VIDEO_LEGACY,
)
from ai_fashion_house.agents.marketing_agent.agent import root_agent
from ai_fashion_house.utils.library import (
    RETENTION_DAYS,
    delete_library_item,
    find_library_image_by_session_and_filename,
    get_library_item,
    list_library_items,
    persist_artifacts_to_library,
    persist_video_artifact_to_library,
    read_library_item_content,
    update_library_item,
)

# Load environment variables
load_dotenv(find_dotenv())
APP_NAME = os.getenv("APP_NAME", str(uuid.uuid4()))

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("AI-Fashion-API")

_BLOB_FIELD_NAMES = frozenset({"data", "image", "content"})


def _summarize_ws_payload(value, *, key: str | None = None):
    """Return a log-safe summary; omit large base64 blobs."""
    if isinstance(value, dict):
        return {k: _summarize_ws_payload(v, key=k) for k, v in value.items()}
    if isinstance(value, list):
        return [_summarize_ws_payload(item, key=key) for item in value]
    if isinstance(value, str) and (
        key in _BLOB_FIELD_NAMES or (key is None and len(value) > 200)
    ):
        return f"<omitted len={len(value)}>"
    if isinstance(value, str) and len(value) > 500:
        return f"{value[:500]}… <truncated len={len(value)}>"
    return value

# Initialize FastAPI app
api = FastAPI(root_path="/api", lifespan=lambda app: lifespan(app))
api.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


async def lifespan(app: FastAPI):
    """Lifespan context manager for FastAPI."""
    logger.info("🚀 Starting Gemini Live Avatar API")
    yield
    logger.info("🛑 Shutting down Gemini Live Avatar API")


async def create_adk_session(root_agent: BaseAgent, user_id: str, session_id: str) -> InMemoryRunner:
    """Initialize an ADK session with a runner."""
    runner = InMemoryRunner(agent=root_agent, app_name=APP_NAME)
    await runner.session_service.create_session(app_name=APP_NAME, user_id=user_id, session_id=session_id)
    return runner


@api.get("/")
async def root() -> dict[str, str]:
    """Health check endpoint."""
    return {"message": "Atelier AI API is running!"}


@api.get("/library")
async def get_library(
    days: int = Query(default=RETENTION_DAYS, ge=1, le=90),
    workflow: str | None = None,
    favorites_only: bool = False,
    search: str | None = None,
) -> dict:
    """List generated images stored in the library (last N days), with linked videos."""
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


class LibraryItemUpdate(BaseModel):
    caption: str | None = None
    notes: str | None = Field(default=None, max_length=500)
    favorite: bool | None = None


@api.get("/library/items/{item_id:path}/content")
async def get_library_item_content(item_id: str) -> Response:
    """Stream a library image through the API (used when GCS signed URLs are unavailable)."""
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
    """Get a single library item."""
    try:
        return get_library_item(item_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@api.patch("/library/items/{item_id:path}")
async def patch_library_item(item_id: str, body: LibraryItemUpdate) -> dict:
    """Update caption, notes, or favorite flag."""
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
    """Delete an image from the library."""
    try:
        delete_library_item(item_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"deleted": True, "id": item_id}


@api.websocket("/ws")
async def websocket_receiver(websocket: WebSocket):
    """WebSocket endpoint for real-time interaction."""
    client_info = f"{websocket.client.host}:{websocket.client.port}"
    logger.info(f"🌐 WebSocket connection from {client_info}")
    await websocket.accept()

    await websocket.send_json({
        "event": "log",
        "data": "WebSocket connection established. You can now send data."
    })

    try:
        while True:
            message = await websocket.receive_json()
            event_type = message.get("event")
            data = message.get("data", {})

            logger.info(
                "📥 Event '%s' from %s: %s",
                event_type,
                client_info,
                _summarize_ws_payload(data),
            )

            if event_type in (FABRIC_WEAVER_WS_START, FABRIC_WEAVER_WS_START_LEGACY):
                await handle_fabric_weaver_images(websocket, data)
                continue

            if event_type in (FABRIC_WEAVER_WS_VIDEO, FABRIC_WEAVER_WS_VIDEO_LEGACY):
                await handle_fabric_weaver_video(websocket, data)
                continue

            if event_type == "start_garment_three_view":
                await handle_garment_three_view(websocket, data)
                continue

            if event_type == "library_generate_video":
                await handle_library_generate_video(websocket, data)
                continue

            if event_type != "start_design":
                await websocket.send_json({"event": "error", "data": "Unknown event type."})
                continue

            prompt = data.get("prompt")
            if not prompt:
                await websocket.send_json({
                    "event": "error",
                    "data": "No prompt provided to start the session."
                })
                continue

            user_id = data.get("user_id", str(uuid.uuid4()))
            session_id = data.get("session_id", str(uuid.uuid4()))
            logger.info(f"🧵 Starting session {session_id} for user {user_id}")

            runner = await create_adk_session(root_agent, user_id, session_id)
            user_content = types.Content(role="user", parts=[types.Part(text=prompt)])

            try:
                async for event in runner.run_async(user_id=user_id, session_id=session_id, new_message=user_content):
                    await handle_event(event, websocket)

                    if event.is_final_response():
                        logger.info(f"✅ Final response for session {session_id}")
                        await send_artifacts(runner, user_id, session_id, websocket)
                        await send_state(runner, user_id, session_id, websocket)
                        break
            except Exception as e:
                logger.error(f"❌ Error during session run: {e}")
                logger.debug(traceback.format_exc())
                await websocket.send_json({
                    "event": "error",
                    "data": f"An error occurred during session: {str(e)}"
                })

    except WebSocketDisconnect:
        logger.info(f"🔌 WebSocket disconnected: {client_info}")
    except Exception as e:
        logger.error(f"❗ Unexpected WebSocket error from {client_info}: {e}")
        logger.debug(traceback.format_exc())
        try:
            await websocket.send_json({
                "event": "error",
                "data": str(e),
            })
        except Exception:
            pass
        await websocket.close(code=1011, reason="Internal server error")


async def handle_fabric_weaver_images(websocket: WebSocket, data: dict) -> None:
    """Handle fabric reference upload: analyze and generate garment images."""
    session_id = data.get("session_id", str(uuid.uuid4()))
    extra_constraints = data.get("extra_constraints", "")
    include_grid = data.get("include_grid", True)

    images_payload = data.get("images")
    if not images_payload:
        image_b64 = data.get("image")
        if image_b64:
            images_payload = [{
                "data": image_b64,
                "mime_type": data.get("mime_type", "image/png"),
            }]

    if not images_payload:
        await websocket.send_json({
            "event": "error",
            "data": {"workflow": FABRIC_WEAVER_WORKFLOW, "phase": "images", "message": "No image provided."},
        })
        return

    await websocket.send_json({
        "event": "log",
        "data": {"workflow": FABRIC_WEAVER_WORKFLOW, "phase": "images", "message": "正在解析面料面料比例并生成成衣效果图..."},
    })

    try:
        result = await run_garment_generation(
            images_payload, session_id, extra_constraints, include_grid=include_grid
        )

        await websocket.send_json({
            "event": "text_response",
            "data": {
                "workflow": FABRIC_WEAVER_WORKFLOW,
                "phase": "images",
                "author": "fabric_weaver_director",
                "text": result["fabric_analysis"],
                "is_final": True,
            },
        })

        for artifact in result["artifacts"]:
            await websocket.send_json({
                "event": "artifact",
                "data": {"workflow": FABRIC_WEAVER_WORKFLOW, "phase": "images", **artifact},
            })

        persist_artifacts_to_library(
            result["artifacts"],
            workflow=FABRIC_WEAVER_WORKFLOW,
            session_id=result["session_id"],
        )

        await websocket.send_json({
            "event": FABRIC_WEAVER_IMAGES_COMPLETE,
            "data": {
                "workflow": FABRIC_WEAVER_WORKFLOW,
                "phase": "images",
                "session_id": result["session_id"],
            },
        })
    except Exception as e:
        logger.error(f"❌ Fabric weaver image generation error: {e}")
        logger.debug(traceback.format_exc())
        await websocket.send_json({
            "event": "error",
            "data": {"workflow": FABRIC_WEAVER_WORKFLOW, "phase": "images", "message": str(e)},
        })


async def handle_garment_three_view(websocket: WebSocket, data: dict) -> None:
    """Handle garment reference upload and generate front/side/back views."""
    session_id = data.get("session_id", str(uuid.uuid4()))

    images_payload = data.get("images")
    if not images_payload:
        image_b64 = data.get("image")
        if image_b64:
            images_payload = [{
                "data": image_b64,
                "mime_type": data.get("mime_type", "image/png"),
            }]

    if not images_payload:
        await websocket.send_json({
            "event": "error",
            "data": {"workflow": "garment_three_view", "message": "No image provided."},
        })
        return

    await websocket.send_json({
        "event": "log",
        "data": {"workflow": "garment_three_view", "message": "正在生成服装三视图…"},
    })

    aspect_ratio = data.get("aspect_ratio", "")

    try:
        result = await run_three_view_generation(
            images_payload,
            session_id,
            aspect_ratio=aspect_ratio,
        )

        for artifact in result["artifacts"]:
            await websocket.send_json({
                "event": "artifact",
                "data": {"workflow": "garment_three_view", **artifact},
            })

        persist_artifacts_to_library(
            result["artifacts"],
            workflow="garment_three_view",
            session_id=result["session_id"],
        )

        await websocket.send_json({
            "event": "garment_three_view_complete",
            "data": {
                "workflow": "garment_three_view",
                "session_id": result["session_id"],
            },
        })
    except Exception as e:
        logger.error(f"❌ Garment three-view generation error: {e}")
        logger.debug(traceback.format_exc())
        await websocket.send_json({
            "event": "error",
            "data": {"workflow": "garment_three_view", "message": str(e)},
        })


async def handle_library_generate_video(websocket: WebSocket, data: dict) -> None:
    """Generate a motion video from a library image and save it to the library."""
    item_id = data.get("item_id")
    scene_description = data.get("scene_description", "")

    if not item_id:
        await websocket.send_json({
            "event": "error",
            "data": {"workflow": "library_video", "message": "Missing item_id."},
        })
        return

    await websocket.send_json({
        "event": "log",
        "data": {"workflow": "library_video", "message": "正在从作品库图片生成动态视频…"},
    })

    try:
        item = get_library_item(item_id)
        result = await run_video_from_gcs_uri(item["gcs_uri"], scene_description)
        saved_video = None

        for artifact in result["artifacts"]:
            artifact_payload = {
                "workflow": "library_video",
                "library_item_id": item_id,
                **artifact,
            }
            await websocket.send_json({
                "event": "artifact",
                "data": artifact_payload,
            })
            saved_video = persist_video_artifact_to_library(
                artifact,
                workflow=item.get("workflow", "library_video"),
                source_image_id=item_id,
                session_id=item.get("session_id", ""),
                scene_description=result["scene_description"],
            )

        await websocket.send_json({
            "event": "library_video_complete",
            "data": {
                "workflow": "library_video",
                "library_item_id": item_id,
                "scene_description": result["scene_description"],
                "library_video": saved_video,
            },
        })
    except FileNotFoundError:
        await websocket.send_json({
            "event": "error",
            "data": {"workflow": "library_video", "message": "作品库图片不存在或已被删除。"},
        })
    except Exception as e:
        logger.error(f"❌ Library video generation error: {e}")
        logger.debug(traceback.format_exc())
        await websocket.send_json({
            "event": "error",
            "data": {"workflow": "library_video", "message": str(e)},
        })


async def handle_fabric_weaver_video(websocket: WebSocket, data: dict) -> None:
    """Handle video generation from a selected garment image."""
    session_id = data.get("session_id")
    selected_image = data.get("selected_image")
    scene_description = data.get("scene_description", "")

    if not session_id:
        await websocket.send_json({
            "event": "error",
            "data": {"workflow": FABRIC_WEAVER_WORKFLOW, "phase": "video", "message": "Missing session_id."},
        })
        return

    await websocket.send_json({
        "event": "log",
        "data": {"workflow": FABRIC_WEAVER_WORKFLOW, "phase": "video", "message": "正在生成动态展示视频..."},
    })

    try:
        result = await run_video_generation(session_id, int(selected_image), scene_description)
        source_filename = f"garment_image_{int(selected_image)}.png"
        source_item = find_library_image_by_session_and_filename(session_id, source_filename)
        source_image_id = source_item["id"] if source_item else ""
        saved_video = None

        for artifact in result["artifacts"]:
            await websocket.send_json({
                "event": "artifact",
                "data": {"workflow": FABRIC_WEAVER_WORKFLOW, "phase": "video", **artifact},
            })
            saved_video = persist_video_artifact_to_library(
                artifact,
                workflow=FABRIC_WEAVER_WORKFLOW,
                source_image_id=source_image_id,
                session_id=result["session_id"],
                scene_description=result.get("scene_description", scene_description),
            )

        await websocket.send_json({
            "event": FABRIC_WEAVER_VIDEO_COMPLETE,
            "data": {
                "workflow": FABRIC_WEAVER_WORKFLOW,
                "phase": "video",
                "session_id": result["session_id"],
                "selected_image": result["selected_image"],
                "library_video": saved_video,
                "source_image_id": source_image_id,
            },
        })
    except Exception as e:
        logger.error(f"❌ Fabric weaver video generation error: {e}")
        logger.debug(traceback.format_exc())
        await websocket.send_json({
            "event": "error",
            "data": {"workflow": FABRIC_WEAVER_WORKFLOW, "phase": "video", "message": str(e)},
        })


async def handle_event(event: ADKEvent, websocket: WebSocket) -> None:
    """Send structured event data to WebSocket based on ADK event."""
    if not event.content or not event.content.parts:
        return

    part = event.content.parts[0]
    is_final = event.is_final_response()
    payload = {"author": event.author, "is_final": is_final}

    if part.function_call:
        logger.info(f"🔧 Function call: {part.function_call.name}")
        await websocket.send_json({
            "event": "function_call",
            "data": {**payload, "function_name": part.function_call.name, "arguments": part.function_call.args}
        })
    elif part.function_response:
        await websocket.send_json({
            "event": "function_response",
            "data": {**payload, "function_name": part.function_response.name, "response": part.function_response.response}
        })
    elif part.text:
        await websocket.send_json({
            "event": "text_response",
            "data": {**payload, "text": part.text}
        })


# async def send_artifacts(
#     runner: InMemoryRunner,
#     user_id: str,
#     session_id: str,
#     websocket: WebSocket
# ) -> None:
#     """Send all artifacts generated in a session to the WebSocket."""
#     artifact_keys = await runner.artifact_service.list_artifact_keys(
#         app_name=APP_NAME, user_id=user_id, session_id=session_id
#     )
#     desired_sorted_keys =["met_rag_results.csv", "moodboard.png", "generated_image.png", "generated_video.mp4"]
#     for key in artifact_keys:
#         artifact = await runner.artifact_service.load_artifact(
#             app_name=APP_NAME, user_id=user_id, session_id=session_id, filename=key
#         )
#         logger.info(f"📦 Sending artifact: {key} ({artifact.inline_data.mime_type})")
#         encoded = base64.b64encode(artifact.inline_data.data).decode("utf-8")
#         await websocket.send_json({
#             "event": "artifact",
#             "data": {
#                 "filename": key,
#                 "mime_type": artifact.inline_data.mime_type,
#                 "content": encoded
#             }
#         })
async def send_artifacts(
    runner: InMemoryRunner,
    user_id: str,
    session_id: str,
    websocket: WebSocket
) -> None:
    """Send all artifacts generated in a session to the WebSocket in a defined order, including section names."""
    artifact_keys = await runner.artifact_service.list_artifact_keys(
        app_name=APP_NAME, user_id=user_id, session_id=session_id
    )

    # Design workshop gallery: inspirations + fashion image only (no video).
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
            app_name=APP_NAME, user_id=user_id, session_id=session_id, filename=key
        )
        logger.info(f"📦 Sending artifact: {key} ({artifact.inline_data.mime_type})")
        encoded = base64.b64encode(artifact.inline_data.data).decode("utf-8")
        section_key = artifact_sections.get(key)
        artifact_payload = {
            "filename": key,
            "mime_type": artifact.inline_data.mime_type,
            "section_key": section_key,
            "section_name": section_key or key,
            "content": encoded,
        }
        await websocket.send_json({
            "event": "artifact",
            "data": artifact_payload,
        })
        persist_artifacts_to_library(
            [artifact_payload],
            workflow="marketing",
            session_id=session_id,
        )



async def send_state(
    runner: InMemoryRunner,
    user_id: str,
    session_id: str,
    websocket: WebSocket
) -> None:
    """Send the current state of the session to the WebSocket."""
    session = await runner.session_service.get_session(
        app_name=APP_NAME, user_id=user_id, session_id=session_id
    )
    state = session.state if session else {}
    logger.info(f"📊 Sending session state for {session_id}: {state}")
    await websocket.send_json({
        "event": "state",
        "data": state
    })


