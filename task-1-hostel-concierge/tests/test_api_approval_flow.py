import json
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.api import main as api_main


def test_chat_pauses_for_approval_and_resumes_only_after_guest_decision(
    monkeypatch, tmp_path
) -> None:
    calls = []

    async def fake_run_conversation(**kwargs):
        calls.append(kwargs)
        if kwargs.get("approval") is None:
            return {
                "messages": [{"content": "I have prepared your checkout request."}],
                "__interrupt__": [
                    SimpleNamespace(
                        value={
                            "type": "checkout_change_approval",
                            "booking_id": "BK-10001",
                            "current_checkout_date": "2027-01-18",
                            "requested_checkout_date": "2027-01-19",
                            "reason": "Travel plans changed",
                        }
                    )
                ],
            }
        return {"messages": [{"content": "Your decision has been processed."}]}

    monkeypatch.setenv(
        "HOSTEL_DEMO_TOKENS",
        json.dumps({"guest-one-token": "guest-1001"}),
    )
    monkeypatch.setattr(
        api_main,
        "store",
        api_main.SessionStore(tmp_path / "api-sessions.sqlite"),
    )
    monkeypatch.setattr(api_main, "run_conversation", fake_run_conversation)
    client = TestClient(api_main.app)
    headers = {"Authorization": "Bearer guest-one-token"}

    started = client.post(
        "/api/chat",
        headers=headers,
        json={"message": "Please extend my checkout by one day."},
    )
    assert started.status_code == 200
    payload = started.json()
    assert payload["status"] == "approval_required"
    assert payload["approval"]["requested_checkout_date"] == "2027-01-19"
    session_id = payload["session_id"]

    blocked = client.post(
        "/api/chat",
        headers=headers,
        json={"session_id": session_id, "message": "Actually, another question."},
    )
    assert blocked.status_code == 409

    decided = client.post(
        f"/api/approvals/{session_id}",
        headers=headers,
        json={"approved": True},
    )
    assert decided.status_code == 200
    assert decided.json()["status"] == "completed"
    assert calls[1]["approval"] == {"approved": True}
    assert calls[1]["session_id"] == session_id


def test_guest_cannot_approve_another_guests_conversation(monkeypatch, tmp_path) -> None:
    async def fake_run_conversation(**kwargs):
        return {
            "messages": [{"content": "Approval is required."}],
            "__interrupt__": [
                SimpleNamespace(
                    value={
                        "type": "checkout_change_approval",
                        "booking_id": "BK-10001",
                        "requested_checkout_date": "2027-01-19",
                    }
                )
            ],
        }

    monkeypatch.setenv(
        "HOSTEL_DEMO_TOKENS",
        json.dumps(
            {
                "guest-one-token": "guest-1001",
                "guest-two-token": "guest-1002",
            }
        ),
    )
    monkeypatch.setattr(
        api_main,
        "store",
        api_main.SessionStore(tmp_path / "api-sessions.sqlite"),
    )
    monkeypatch.setattr(api_main, "run_conversation", fake_run_conversation)
    client = TestClient(api_main.app)

    created = client.post(
        "/api/chat",
        headers={"Authorization": "Bearer guest-one-token"},
        json={"message": "Extend my checkout."},
    )
    session_id = created.json()["session_id"]

    response = client.post(
        f"/api/approvals/{session_id}",
        headers={"Authorization": "Bearer guest-two-token"},
        json={"approved": True},
    )
    assert response.status_code == 404
