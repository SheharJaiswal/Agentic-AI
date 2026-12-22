import pytest
from langgraph.errors import GraphRecursionError

from app.agent import runtime


class FakeCheckpointerContext:
    async def __aenter__(self):
        return object()

    async def __aexit__(self, exc_type, exc, traceback):
        return False


class LoopingAgent:
    async def ainvoke(self, input_value, config):
        raise GraphRecursionError("internal graph recursion details")


@pytest.mark.asyncio
async def test_step_limit_returns_user_facing_message(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("CHECKPOINT_DB", str(tmp_path / "checkpoints.sqlite"))
    monkeypatch.setenv("MAX_AGENT_STEPS", "2")
    monkeypatch.setattr(
        runtime.AsyncSqliteSaver,
        "from_conn_string",
        lambda _: FakeCheckpointerContext(),
    )

    async def fake_create_agent(**kwargs):
        return LoopingAgent()

    monkeypatch.setattr(runtime, "create_concierge_agent", fake_create_agent)

    result = await runtime.run_conversation(
        guest_id="guest-1001",
        session_id="step-limit-test",
        message="Please help me.",
    )

    assert result["stop_reason"] == "step_limit"
    assert runtime.STEP_LIMIT_MESSAGE in result["messages"][0].content
    assert "internal graph recursion details" not in result["messages"][0].content
