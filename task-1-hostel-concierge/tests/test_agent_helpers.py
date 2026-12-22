import pytest

from app.agent.graph import _as_dict


def test_as_dict_accepts_dictionary() -> None:
    assert _as_dict({"ok": True}) == {"ok": True}


def test_as_dict_parses_json_string() -> None:
    assert _as_dict('{"status":"ok"}') == {"status": "ok"}


def test_as_dict_rejects_unexpected_payload() -> None:
    with pytest.raises(ValueError):
        _as_dict("not json")


@pytest.mark.asyncio
async def test_langgraph_agent_connects_to_mcp_server(monkeypatch, tmp_path) -> None:
    from langchain_core.language_models.fake_chat_models import FakeListChatModel

    from app.agent.graph import create_concierge_agent

    data_path = tmp_path / "hostel-data.json"
    source = (
        __import__("pathlib").Path(__file__).resolve().parents[1]
        / "data"
        / "hostel-data.json"
    )
    data_path.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setenv("HOSTEL_APPROVAL_SECRET", "test-secret-that-is-at-least-32-chars")
    monkeypatch.setenv("HOSTEL_DATA_PATH", str(data_path))

    graph = await create_concierge_agent(
        guest_id="guest-1001",
        model=FakeListChatModel(responses=["Hello!"]),
    )

    assert "agent" in graph.nodes
    assert "tools" in graph.nodes
