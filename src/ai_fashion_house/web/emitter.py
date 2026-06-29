"""Event emitter abstraction for SSE job streaming."""

from __future__ import annotations

import asyncio
from typing import Any, Protocol


class EventEmitter(Protocol):
    async def emit(self, event: str, data: Any) -> None: ...


class QueueEmitter:
    """Writes workflow events into a job queue consumed by the SSE generator."""

    def __init__(self, queue: asyncio.Queue) -> None:
        self._queue = queue

    async def emit(self, event: str, data: Any) -> None:
        await self._queue.put(("event", event, data))
        # Yield so the SSE stream can flush before the next blocking workflow step.
        await asyncio.sleep(0)

    async def done(self, job_id: str, workflow: str, **extra: Any) -> None:
        await self.emit(
            "done",
            {"job_id": job_id, "status": "completed", "workflow": workflow, **extra},
        )

    async def close(self) -> None:
        await self._queue.put(("close", None, None))
