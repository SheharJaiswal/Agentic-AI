import json

from fastapi.testclient import TestClient

from app.api.main import _extract_reply, app, store


def test_chat_requires_bearer_auth() -> None:
    client = TestClient(app)
    response = client.post("/api/chat", json={"message": "What is my booking?"})
    assert response.status_code == 401


def test_conversation_is_owned_by_authenticated_guest(monkeypatch, tmp_path) -> None:
    from app.api import main as api_main

    async def fake_run_conversation(**kwargs):
        return {"messages": [{"content": "Welcome to Sunrise Hostel!"}]}

    monkeypatch.setenv(
        "HOSTEL_DEMO_TOKENS",
        json.dumps({"token-guest-1001": "guest-1001", "token-guest-1002": "guest-1002"}),
    )
    monkeypatch.setattr(api_main, "store", type(store)(tmp_path / "sessions.sqlite"))
    monkeypatch.setattr(api_main, "run_conversation", fake_run_conversation)
    client = TestClient(app)

    created = client.post(
        "/api/chat",
        headers={"Authorization": "Bearer token-guest-1001"},
        json={"message": "Hello"},
    )
    assert created.status_code == 200
    session_id = created.json()["session_id"]

    own = client.get(
        f"/api/conversations/{session_id}",
        headers={"Authorization": "Bearer token-guest-1001"},
    )
    other = client.get(
        f"/api/conversations/{session_id}",
        headers={"Authorization": "Bearer token-guest-1002"},
    )
    assert own.status_code == 200
    assert own.json()["history"][0]["content"] == "Hello"
    assert other.status_code == 404



def test_extract_reply_unwraps_mcp_text_without_metadata() -> None:
    result = {
        "messages": [
            {
                "content": '[{"type":"text","text":"Your booking is confirmed.","extras":{"signature":"secret"}}]'
            }
        ]
    }
    assert _extract_reply(result) == "Your booking is confirmed."
