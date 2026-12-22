import json

from fastapi.testclient import TestClient

from app.api.main import app, store


def test_chat_requires_bearer_auth() -> None:
    client = TestClient(app)
    response = client.post("/api/chat", json={"message": "What is my booking?"})
    assert response.status_code == 401


def test_conversation_is_owned_by_authenticated_guest(monkeypatch, tmp_path) -> None:
    from app.api import main as api_main

    monkeypatch.setenv(
        "HOSTEL_DEMO_TOKENS",
        json.dumps({"token-guest-1001": "guest-1001", "token-guest-1002": "guest-1002"}),
    )
    monkeypatch.setattr(api_main, "store", type(store)(tmp_path / "sessions.sqlite"))
    client = TestClient(app)

    created = client.post(
        "/api/chat",
        headers={"Authorization": "Bearer token-guest-1001"},
        json={"message": "Hello"},
    )
    assert created.status_code == 502  # Agent is not configured in this API isolation test.
    # The failed agent call still created a session; its identifier is intentionally
    # not returned on failure, so create one directly to exercise ownership.
    session = api_main.store.create("guest-1001")
    own = client.get(
        f"/api/conversations/{session['session_id']}",
        headers={"Authorization": "Bearer token-guest-1001"},
    )
    other = client.get(
        f"/api/conversations/{session['session_id']}",
        headers={"Authorization": "Bearer token-guest-1002"},
    )
    assert own.status_code == 200
    assert other.status_code == 404
