"""Server-Sent Events formatting and streaming."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from typing import Any

from .jobs import Job, job_registry

logger = logging.getLogger("AI-Fashion-API")

SSE_HEARTBEAT_SECONDS = 20


def format_sse_event(event: str, data: Any) -> str:
    payload = json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n"


async def sse_event_generator(job: Job) -> AsyncIterator[str]:
    """Yield SSE frames from a job queue until the workflow closes the stream."""
    try:
        while True:
            try:
                kind, event, data = await asyncio.wait_for(
                    job.queue.get(),
                    timeout=SSE_HEARTBEAT_SECONDS,
                )
            except asyncio.TimeoutError:
                yield ": ping\n\n"
                continue

            if kind == "close":
                break

            if kind == "event":
                yield format_sse_event(event, data)
                if event == "done":
                    job.status = "completed"
                    break
                continue

            logger.warning("Unknown queue item kind: %s", kind)
    finally:
        job_registry.remove_job(job.id)
