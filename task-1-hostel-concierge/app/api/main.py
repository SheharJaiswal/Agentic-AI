"""FastAPI application for the authenticated Sunrise Hostel concierge."""
import json
import logging
from contextlib import asynccontextmanager
from typing import Any

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException

load_dotenv()

from app.agent.runtime import run_conversation
from app.api.auth import get_current_guest
from app.api.schemas import (
    ApprovalRequest,
    ChatRequest,
    ChatResponse,
    ConversationResponse,
)
from app.api.sessions import SessionStore
from app.guardrails import InputGuard, ResponseGuard


logger = logging.getLogger(__name__)


def _json_safe(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return _json_safe(value.model_dump())
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def _extract_interrupt(result: dict[str, Any]) -> dict[str, Any] | None:
    interrupts = result.get("__interrupt__", [])
    if not interrupts:
        return None
    first = interrupts[0]
    payload = getattr(first, "value", first)
    return _json_safe(payload) if isinstance(payload, dict) else {"message": str(payload)}


def _extract_reply(result: dict[str, Any]) -> str | None:
    """Return guest-facing text without serializing MCP metadata or signatures."""
    messages = result.get("messages", [])
    if not messages:
        return None
    last = messages[-1]
    content = getattr(last, "content", None)
    if content is None and isinstance(last, dict):
        content = last.get("content")

    if isinstance(content, str):
        try:
            decoded = json.loads(content)
        except json.JSONDecodeError:
            return ResponseGuard.validate_guest_reply(content)
        content = decoded

    if isinstance(content, (list, tuple)):
        text_parts = []
        for block in content:
            if isinstance(block, dict):
                text_value = block.get("text")
            else:
                text_value = getattr(block, "text", None)
            if isinstance(text_value, str):
                text_parts.append(text_value)
        if text_parts:
            return ResponseGuard.validate_guest_reply("\\n".join(text_parts))

    if isinstance(content, dict):
        text_value = content.get("text")
        if isinstance(text_value, str):
            return ResponseGuard.validate_guest_reply(text_value)

    if content is not None:
        return ResponseGuard.validate_guest_reply(str(content))
    return None


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield


app = FastAPI(
    title="Sunrise Hostel Concierge API",
    version="0.1.0",
    description="Guest-scoped chat and explicit approval endpoints for the demo agent.",
    lifespan=lifespan,
)
store = SessionStore()


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    guest_id: str = Depends(get_current_guest),
) -> ChatResponse:
    try:
        guest_id = InputGuard.validate_guest_id(guest_id)
        message = InputGuard.validate_message(request.message)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    session = (
        store.create(guest_id)
        if request.session_id is None
        else store.get(request.session_id, guest_id)
    )
    if session is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    if session["pending_approval"] is not None:
        raise HTTPException(
            status_code=409,
            detail="This conversation is waiting for an approval decision.",
        )

    try:
        result = await run_conversation(
            guest_id=guest_id,
            session_id=session["session_id"],
            message=message,
        )
    except Exception as exc:
        logger.exception("Concierge agent failed for guest_id=%s", guest_id)
        raise HTTPException(status_code=502, detail="The concierge agent failed.") from exc

    approval = _extract_interrupt(result)
    reply = _extract_reply(result)
    history = session["history"] + [
        {"role": "user", "content": message},
        {"role": "assistant", "content": reply, "approval": approval},
    ]
    store.update(
        session["session_id"],
        guest_id,
        history=history,
        pending_approval=approval,
        status="approval_required" if approval else "completed",
    )
    return ChatResponse(
        session_id=session["session_id"],
        status="approval_required" if approval else "completed",
        reply=reply,
        approval=approval,
    )


@app.post("/api/approvals/{session_id}", response_model=ChatResponse)
async def decide_approval(
    session_id: str,
    request: ApprovalRequest,
    guest_id: str = Depends(get_current_guest),
) -> ChatResponse:
    session = store.get(session_id, guest_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    if session["pending_approval"] is None:
        raise HTTPException(status_code=409, detail="No approval is pending.")

    try:
        result = await run_conversation(
            guest_id=guest_id,
            session_id=session_id,
            message="",
            approval={"approved": request.approved},
        )
    except Exception as exc:
        logger.exception("Could not resume concierge agent for guest_id=%s", guest_id)
        raise HTTPException(
            status_code=502, detail="Could not resume the concierge agent."
        ) from exc

    reply = _extract_reply(result)
    history = session["history"] + [
        {
            "role": "guest_approval",
            "content": "approved" if request.approved else "rejected",
        },
        {"role": "assistant", "content": reply},
    ]
    next_approval = _extract_interrupt(result)
    store.update(
        session_id,
        guest_id,
        history=history,
        pending_approval=next_approval,
        status="approval_required" if next_approval else "completed",
    )
    return ChatResponse(
        session_id=session_id,
        status="approval_required" if next_approval else "completed",
        reply=reply,
        approval=next_approval,
    )


@app.get("/api/conversations/{session_id}", response_model=ConversationResponse)
async def get_conversation(
    session_id: str,
    guest_id: str = Depends(get_current_guest),
) -> ConversationResponse:
    session = store.get(session_id, guest_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return ConversationResponse(**session)
