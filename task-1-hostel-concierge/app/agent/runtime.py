"""Convenience runner with persistent SQLite LangGraph checkpointing."""
import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from langchain_core.messages import AIMessage
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.errors import GraphRecursionError

from app.agent.graph import create_concierge_agent
from app.guardrails import InputGuard


PROJECT_ROOT = Path(__file__).resolve().parents[2]
STEP_LIMIT_MESSAGE = (
    "I couldn't safely complete that request within the configured interaction "
    "limit. Please try a shorter or more specific request."
)


async def run_conversation(
    *,
    guest_id: str,
    session_id: str,
    message: str,
    approval: dict | bool | None = None,
) -> dict[str, Any]:
    """Run or resume one guest conversation using durable SQLite state."""
    load_dotenv()
    guest_id = InputGuard.validate_guest_id(guest_id)
    session_id = InputGuard.validate_session_id(session_id)
    InputGuard.validate_approval(approval)
    if approval is None:
        message = InputGuard.validate_message(message)

    db_path = Path(
        os.getenv(
            "CHECKPOINT_DB",
            str(PROJECT_ROOT / "data" / "checkpoints.sqlite"),
        )
    )
    db_path.parent.mkdir(parents=True, exist_ok=True)

    async with AsyncSqliteSaver.from_conn_string(str(db_path)) as checkpointer:
        agent = await create_concierge_agent(
            guest_id=guest_id,
            checkpointer=checkpointer,
        )
        config = {
            "configurable": {"thread_id": session_id},
            "recursion_limit": int(os.getenv("MAX_AGENT_STEPS", "8")),
        }
        if approval is None:
            input_value = {"messages": [{"role": "user", "content": message}]}
        else:
            from langgraph.types import Command

            input_value = Command(resume=approval)
        try:
            return await agent.ainvoke(input_value, config=config)
        except GraphRecursionError:
            return {
                "messages": [AIMessage(content=STEP_LIMIT_MESSAGE)],
                "stop_reason": "step_limit",
            }
