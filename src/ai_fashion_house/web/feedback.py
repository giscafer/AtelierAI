"""User feedback API (A3)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ai_fashion_house.db.models import FeedbackItem, utc_now
from ai_fashion_house.db.store import FEEDBACK_RATE_LIMIT, get_store
from ai_fashion_house.web.auth import AuthUser, get_current_user, get_optional_user

feedback_router = APIRouter(prefix="/feedback", tags=["feedback"])

FEEDBACK_CATEGORIES = {"bug", "feature", "billing", "other"}
FEEDBACK_STATUSES = {"open", "triaged", "planned", "done", "closed"}


class FeedbackCreateBody(BaseModel):
    category: str = "other"
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=5000)
    email: str | None = None


class FeedbackUpdateBody(BaseModel):
    status: str | None = None
    admin_note: str | None = None


@feedback_router.post("", status_code=201)
async def create_feedback(
    body: FeedbackCreateBody,
    user: Annotated[AuthUser | None, Depends(get_optional_user)],
) -> dict:
    if body.category not in FEEDBACK_CATEGORIES:
        raise HTTPException(status_code=422, detail="Invalid category")

    store = get_store()
    user_id = user.uid if user else None
    email = body.email or (user.email if user else None)

    if user_id:
        recent = store.count_recent_feedback(user_id)
        if recent >= FEEDBACK_RATE_LIMIT:
            raise HTTPException(
                status_code=429,
                detail=f"Rate limit: max {FEEDBACK_RATE_LIMIT} feedback per hour",
            )

    item = FeedbackItem(
        id=str(uuid.uuid4()),
        user_id=user_id,
        email=email,
        category=body.category,
        title=body.title.strip(),
        body=body.body.strip(),
        status="open",
        created_at=utc_now(),
        updated_at=utc_now(),
    )
    store.create_feedback(item)
    return item.to_dict()


@feedback_router.get("/mine")
async def list_my_feedback(
    user: Annotated[AuthUser, Depends(get_current_user)],
) -> dict:
    items = get_store().list_feedback(user_id=user.uid, limit=50)
    return {"feedback": [f.to_dict() for f in items]}
