"""HTTP request and response schemas."""
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    session_id: str | None = None


class ChatResponse(BaseModel):
    session_id: str
    status: str
    reply: str | None = None
    approval: dict[str, Any] | None = None


class ApprovalRequest(BaseModel):
    approved: bool


class ConversationResponse(BaseModel):
    session_id: str
    status: str
    history: list[dict[str, Any]]
    pending_approval: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime
