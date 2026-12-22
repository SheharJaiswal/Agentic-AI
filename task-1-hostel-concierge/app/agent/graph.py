"""LangGraph concierge agent connected to the Sunrise Hostel MCP server."""
import json
import os
import sys
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.tools import StructuredTool
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import interrupt

from app.agent.prompts import SYSTEM_PROMPT
from app.mcp_server.approval import issue_approval_token


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _as_dict(value: Any) -> dict:
    """Normalize MCP adapter tool results into a Python dictionary."""
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    if isinstance(value, list):
        for item in value:
            text = getattr(item, "text", None)
            if text:
                try:
                    parsed = json.loads(text)
                    if isinstance(parsed, dict):
                        return parsed
                except json.JSONDecodeError:
                    continue
    raise ValueError("The hostel tool returned an unexpected response format.")


async def create_concierge_agent(
    *,
    guest_id: str,
    model: ChatOpenAI | None = None,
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
        action: str | None = None,
        reason: str | None = None,
        requested_at: str | None = None,
        pending_change_id: str | None = None,
        approval_token: str | None = None,
    ) -> str:
        """Request an action and pause for approval; never accept model-supplied grants."""
        if pending_change_id is not None or approval_token is not None:
            return json.dumps(
                {"status": "rejected", "message": "Approval credentials are application-only."}
            )
        if action is None or reason is None:
            return json.dumps(
                {"status": "invalid_request", "message": "Action and reason are required."}
            )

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
            "Never supply pending_change_id or approval_token; those are application-only. "
            "If the action is unclear, ask the guest before calling this tool."
        ),
        coroutine=request_action_with_human_approval,
        args_schema=action_tool.args_schema,
    )

    agent_tools = [booking_tool, booking_action_tool]
    chat_model = model or ChatOpenAI(
        model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        temperature=0,
    )
    return create_agent(
        model=chat_model,
        tools=agent_tools,
        system_prompt=SYSTEM_PROMPT,
        checkpointer=checkpointer or MemorySaver(),
        name="sunrise_hostel_concierge",
    )
