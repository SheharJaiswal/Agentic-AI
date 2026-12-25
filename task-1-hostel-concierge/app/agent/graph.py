"""LangGraph concierge agent connected to the Sunrise Hostel MCP server."""
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.tools import StructuredTool
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import interrupt
from pydantic import BaseModel

from app.agent.prompts import SYSTEM_PROMPT
from app.mcp_server.approval import issue_approval_token


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class BookingActionInput(BaseModel):
    """Only the fields the model is permitted to provide."""

    action: Literal["check_in", "check_out"]
    reason: str
    requested_at: str | None = None


def _as_dict(value: Any) -> dict:
    """Normalize MCP adapter results, including CallToolResult content blocks."""
    if isinstance(value, dict):
        # Newer MCP adapters expose structured tool output under this key.
        structured = value.get("structuredContent") or value.get("structured_content")
        if isinstance(structured, dict):
            return structured

        # Depending on the adapter/version, text blocks may be wrapped in content.
        content = value.get("content")
        if content is not None:
            return _as_dict(content)

        text_value = value.get("text")
        if isinstance(text_value, str):
            return _as_dict(text_value)

        # Some adapters return the structured object directly.
        if any(key in value for key in ("status", "found", "bookings", "message")):
            return value

    elif isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return {"message": value}
        if isinstance(parsed, dict):
            return _as_dict(parsed)
        return _as_dict(parsed)

    elif isinstance(value, (list, tuple)):
        for item in value:
            try:
                result = _as_dict(item)
            except ValueError:
                continue
            if result:
                return result

    else:
        # MCP SDK content objects (for example TextContent) expose attributes.
        structured = getattr(value, "structuredContent", None) or getattr(
            value, "structured_content", None
        )
        if isinstance(structured, dict):
            return structured
        content = getattr(value, "content", None)
        if content is not None:
            return _as_dict(content)
        text_value = getattr(value, "text", None)
        if isinstance(text_value, str):
            return _as_dict(text_value)

    raise ValueError(
        "The hostel tool returned an unexpected response format "
        f"({type(value).__name__})."
    )


async def create_concierge_agent(
    *,
    guest_id: str,
    model: ChatGoogleGenerativeAI | None = None,
    checkpointer: Any | None = None,
):
    """Create a guest-scoped LangGraph agent.

    The guest_id must come from authenticated application context, never from
    the chat prompt. Approval tokens are created only inside trusted graph code.
    """
    load_dotenv()
    if not guest_id.strip():
        raise ValueError("A trusted authenticated guest_id is required.")

    approval_secret = os.getenv("HOSTEL_APPROVAL_SECRET", "")
    if len(approval_secret.encode("utf-8")) < 32:
        raise RuntimeError("HOSTEL_APPROVAL_SECRET must contain at least 32 characters.")

    data_path = os.getenv(
        "HOSTEL_DATA_PATH",
        str(PROJECT_ROOT / "data" / "hostel-data.json"),
    )
    mcp_client = MultiServerMCPClient(
        {
            "sunrise_hostel": {
                "transport": "stdio",
                "command": sys.executable,
                "args": ["-m", "app.mcp_server.server"],
                "cwd": str(PROJECT_ROOT),
                "env": {
                    "HOSTEL_GUEST_ID": guest_id,
                    "HOSTEL_DATA_PATH": data_path,
                    "HOSTEL_APPROVAL_SECRET": approval_secret,
                },
            }
        }
    )
    mcp_tools = await mcp_client.get_tools()
    tools_by_name = {tool.name: tool for tool in mcp_tools}

    required = {"get_my_booking", "request_booking_action"}
    missing = required.difference(tools_by_name)
    if missing:
        raise RuntimeError(f"MCP server is missing required tools: {sorted(missing)}")
    if set(tools_by_name) != required:
        raise RuntimeError(
            f"Expected exactly two MCP tools; found {sorted(tools_by_name)}."
        )

    booking_tool = tools_by_name["get_my_booking"]
    action_tool = tools_by_name["request_booking_action"]

    async def request_action_with_human_approval(
        action: Literal["check_in", "check_out"],
        reason: str,
        requested_at: str | None = None,
    ) -> str:
        """Request an action and pause for explicit guest approval."""

        request_result = _as_dict(
            await action_tool.ainvoke(
                {
                    "action": action,
                    "reason": reason,
                    "requested_at": requested_at,
                }
            )
        )
        if request_result.get("status") != "approval_required":
            return json.dumps(request_result)

        decision = interrupt(
            {
                "type": "booking_action_approval",
                "title": f"Approve {action.replace('_', ' ')}?",
                "booking_id": request_result["booking_id"],
                "action": request_result["action"],
                "requested_at": request_result["requested_at"],
                "reason": reason,
                "message": (
                    "The booking will only be changed if you explicitly approve "
                    "this exact action and time."
                ),
            }
        )
        approved = (
            decision is True
            or (isinstance(decision, dict) and decision.get("approved") is True)
        )
        if not approved:
            return json.dumps(
                {
                    "status": "rejected",
                    "message": (
                        f"The {action.replace('_', ' ')} action was not approved. "
                        "Your booking is unchanged."
                    ),
                }
            )

        token = issue_approval_token(
            guest_id=guest_id,
            pending_change_id=request_result["pending_change_id"],
            booking_id=request_result["booking_id"],
            action=request_result["action"],
            requested_at=request_result["requested_at"],
        )
        applied = await action_tool.ainvoke(
            {
                "pending_change_id": request_result["pending_change_id"],
                "approval_token": token,
            }
        )
        return json.dumps(_as_dict(applied))

    booking_action_tool = StructuredTool.from_function(
        name="request_booking_action",
        description=(
            "Request a check-in or checkout action. This always pauses for explicit "
            "guest approval before changing a booking. Use action check_in or check_out. "
            "For checkout, provide requested_at as ISO 8601 date-time with timezone. "
            "If the action is unclear, ask the guest before calling this tool."
        ),
        coroutine=request_action_with_human_approval,
        args_schema=BookingActionInput,
    )

    agent_tools = [booking_tool, booking_action_tool]
    chat_model = model or ChatGoogleGenerativeAI(
        model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
        temperature=0,
    )
    # Give the model an authoritative clock so words like 'tomorrow' are
    # resolved against the hostel's local timezone, not the model's prior.
    hostel_now = datetime.now(timezone(timedelta(hours=5, minutes=30)))
    contextual_system_prompt = (
        f"{SYSTEM_PROMPT}\n\n"
        f"Authoritative current date and time at the hostel: "
        f"{hostel_now.isoformat(timespec='seconds')} (Asia/Kolkata). "
        "Resolve relative dates such as today, tomorrow, and next Monday "
        "from this timestamp. For checkout, pass the exact requested local "
        "date and time as an ISO 8601 timestamp including +05:30. "
        "Do not use a date inferred from your model training or prior."
    )
    return create_agent(
        model=chat_model,
        tools=agent_tools,
        system_prompt=contextual_system_prompt,
        checkpointer=checkpointer or MemorySaver(),
        name="sunrise_hostel_concierge",
    )
