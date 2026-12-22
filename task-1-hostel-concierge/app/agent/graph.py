"""LangGraph concierge agent connected to the Sunrise Hostel MCP server."""
import json
import os
import sys
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from langchain_core.tools import StructuredTool
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import MemorySaver
from langgraph.prebuilt import create_react_agent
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
    the chat prompt. The approval-only MCP tool is kept out of the model toolset.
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

    required = {
        "get_my_booking",
        "get_hostel_information",
        "request_checkout_change",
        "approve_checkout_change",
    }
    missing = required.difference(tools_by_name)
    if missing:
        raise RuntimeError(f"MCP server is missing required tools: {sorted(missing)}")

    booking_tool = tools_by_name["get_my_booking"]
    information_tool = tools_by_name["get_hostel_information"]
    request_tool = tools_by_name["request_checkout_change"]
    approval_tool = tools_by_name["approve_checkout_change"]

    async def request_checkout_with_human_approval(
        requested_checkout_date: str,
        reason: str,
    ) -> str:
        """Request a later checkout date and pause for explicit guest approval."""
        request_result = _as_dict(
            await request_tool.ainvoke(
                {
                    "requested_checkout_date": requested_checkout_date,
                    "reason": reason,
                }
            )
        )
        if request_result.get("status") != "approval_required":
            return json.dumps(request_result)

        # The request operation is idempotent while a request is pending. This
        # allows the tool node to replay safely when the interrupt is resumed.
        decision = interrupt(
            {
                "type": "checkout_change_approval",
                "title": "Approve checkout date change?",
                "booking_id": request_result["booking_id"],
                "current_checkout_date": request_result["current_checkout_date"],
                "requested_checkout_date": request_result["requested_checkout_date"],
                "reason": reason,
                "message": (
                    "The booking will only be changed if you explicitly approve "
                    "this exact request."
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
                        "The checkout change was not approved. "
                        "Your booking is unchanged."
                    ),
                }
            )

        token = issue_approval_token(
            guest_id=guest_id,
            pending_change_id=request_result["pending_change_id"],
            booking_id=request_result["booking_id"],
            requested_checkout_date=request_result["requested_checkout_date"],
        )
        applied = await approval_tool.ainvoke(
            {
                "pending_change_id": request_result["pending_change_id"],
                "approval_token": token,
            }
        )
        return json.dumps(_as_dict(applied))

    checkout_tool = StructuredTool.from_function(
        name="request_checkout_change",
        description=(
            "Request a later checkout date. This always pauses for explicit guest "
            "approval before changing the booking. Provide date as YYYY-MM-DD and a reason."
        ),
        coroutine=request_checkout_with_human_approval,
        args_schema=request_tool.args_schema,
    )

    # Deliberately exclude approve_checkout_change from the LLM-visible tools.
    agent_tools = [booking_tool, information_tool, checkout_tool]
    chat_model = model or ChatOpenAI(
        model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        temperature=0,
    )
    return create_react_agent(
        model=chat_model,
        tools=agent_tools,
        prompt=SYSTEM_PROMPT,
        checkpointer=checkpointer or MemorySaver(),
        name="sunrise_hostel_concierge",
    )
