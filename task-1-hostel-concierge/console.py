"""Interactive terminal client for the Sunrise Hostel Concierge API."""

from __future__ import annotations

import getpass
import os
import sys
from typing import Any

import httpx
from dotenv import load_dotenv


DEFAULT_API_URL = "http://127.0.0.1:8000"


def _format_approval(approval: dict[str, Any]) -> None:
    """Display the meaningful details of a LangGraph approval interrupt."""
    print("\n" + "=" * 56)
    print("HUMAN APPROVAL REQUIRED")
    print("=" * 56)

    message = approval.get("message")
    if message:
        print(message)

    action = approval.get("action")
    if action:
        print(f"Action: {str(action).replace('_', ' ').title()}")

    requested_at = approval.get("requested_at")
    if requested_at:
        print(f"Requested date/time: {requested_at}")

    reason = approval.get("reason")
    if reason:
        print(f"Reason: {reason}")

    print("=" * 56)


def _read_approval_decision() -> bool:
    """Prompt until the guest explicitly enters yes or no."""
    while True:
        answer = input("Do you approve this action? [y/n]: ").strip().lower()
        if answer in {"y", "yes"}:
            return True
        if answer in {"n", "no"}:
            return False
        print("Please enter 'y' to approve or 'n' to reject.")


def _print_api_error(response: httpx.Response) -> None:
    """Print a useful API error without exposing request headers or credentials."""
    try:
        payload = response.json()
    except ValueError:
        payload = response.text

    if isinstance(payload, dict):
        detail = payload.get("detail", payload)
    else:
        detail = payload

    print(f"\nAPI error ({response.status_code}): {detail}")


def _post_chat(
    client: httpx.Client,
    message: str,
    session_id: str | None,
) -> dict[str, Any] | None:
    payload: dict[str, Any] = {"message": message}
    if session_id:
        payload["session_id"] = session_id

    try:
        response = client.post("/api/chat", json=payload)
    except httpx.RequestError as exc:
        print(f"Could not reach the concierge API: {exc}")
        return None

    if not response.is_success:
        _print_api_error(response)
        return None

    return response.json()


def _post_approval(
    client: httpx.Client,
    session_id: str,
    approved: bool,
) -> dict[str, Any] | None:
    try:
        response = client.post(
            f"/api/approvals/{session_id}",
            json={"approved": approved},
        )
    except httpx.RequestError as exc:
        print(f"Could not reach the concierge API: {exc}")
        return None

    if not response.is_success:
        _print_api_error(response)
        return None

    return response.json()


def _show_response(result: dict[str, Any]) -> None:
    reply = result.get("reply")
    if reply:
        print(f"\nConcierge:\n{reply}")
    elif result.get("status") == "approval_required":
        print("\nConcierge is waiting for your approval.")


def _handle_approval(
    client: httpx.Client,
    session_id: str,
    result: dict[str, Any],
) -> dict[str, Any] | None:
    """Resolve interrupts and resume the same persisted conversation."""
    current = result

    while current.get("status") == "approval_required" or current.get("approval"):
        approval = current.get("approval")
        if not isinstance(approval, dict):
            print("The API reported a pending approval but returned no approval details.")
            print(f"Use GET /api/conversations/{session_id} to inspect the session.")
            return current

        _format_approval(approval)
        approved = _read_approval_decision()
        current = _post_approval(client, session_id, approved)
        if current is None:
            return None

        _show_response(current)

    return current


def run_console() -> int:
    """Run the interactive chatbot against an already-running FastAPI server."""
    load_dotenv()
    api_url = os.getenv("HOSTEL_API_URL", DEFAULT_API_URL).rstrip("/")
    token = os.getenv("HOSTEL_CONSOLE_TOKEN", "").strip()
    if not token:
        token = getpass.getpass("Enter your hostel access token: ").strip()

    if not token:
        print("An access token is required.")
        return 1

    headers = {"Authorization": f"Bearer {token}"}

    print("\n" + "=" * 56)
    print("SUNRISE HOSTEL CONCIERGE")
    print("=" * 56)
    print(f"Connecting to {api_url} ...")

    try:
        with httpx.Client(
            base_url=api_url,
            headers=headers,
            timeout=httpx.Timeout(60.0, connect=5.0),
        ) as client:
            try:
                health = client.get("/health")
            except httpx.RequestError as exc:
                print(f"Could not reach the API: {exc}")
                print("Start it in another terminal with:")
                print("  uv run uvicorn app.api.main:app --reload")
                return 1

            if not health.is_success:
                _print_api_error(health)
                return 1

            print("Connected. Your access token will be validated on your first chat request.")
            print("Type 'exit' or 'quit' to end the conversation.\n")

            session_id: str | None = None

            while True:
                try:
                    message = input("You: ").strip()
                except (EOFError, KeyboardInterrupt):
                    print("\nGoodbye!")
                    return 0

                if not message:
                    continue
                if message.lower() in {"exit", "quit"}:
                    print("Goodbye!")
                    return 0

                result = _post_chat(client, message, session_id)
                if result is None:
                    continue

                returned_session_id = result.get("session_id")
                if isinstance(returned_session_id, str):
                    session_id = returned_session_id

                _show_response(result)

                if result.get("status") == "approval_required" or result.get("approval"):
                    if not session_id:
                        print("The API did not return a session ID; cannot resume approval.")
                        continue
                    resolved = _handle_approval(client, session_id, result)
                    if resolved is None:
                        print("Approval could not be completed. You can retry or inspect the session.")
    except httpx.InvalidURL as exc:
        print(f"Invalid HOSTEL_API_URL: {exc}")
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(run_console())
