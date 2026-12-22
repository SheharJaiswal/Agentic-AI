"""MCP server exposing exactly two agent tools for Sunrise Hostel."""
import os
from datetime import datetime
from typing import Literal

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

from app.services.hostel_service import HostelService


def create_server() -> FastMCP:
    load_dotenv()
    guest_id = os.getenv("HOSTEL_GUEST_ID", "").strip()
    if not guest_id:
        raise RuntimeError(
            "HOSTEL_GUEST_ID is required. Inject it from trusted authenticated "
            "application context; never obtain it from the user prompt."
        )

    service = HostelService(guest_id=guest_id)
    server = FastMCP("sunrise-hostel-concierge")

    @server.tool()
    def get_my_booking() -> dict:
        """Read the authenticated guest's booking and public hostel information."""
        return service.get_my_booking()

    @server.tool()
    def request_booking_action(
        action: Literal["check_in", "check_out"] | None = None,
        reason: str | None = None,
        requested_at: str | None = None,
        pending_change_id: str | None = None,
        approval_token: str | None = None,
    ) -> dict:
        """Request a check-in/checkout action, or apply it with a trusted grant.

        Normal model calls provide action + reason and, for checkout, an exact
        ISO 8601 requested_at timestamp. This only creates a pending request.
        The trusted graph calls this same tool with pending_change_id and a
        server-issued approval_token after the guest explicitly approves.
        """
        if approval_token is not None or pending_change_id is not None:
            if not approval_token or not pending_change_id:
                raise ValueError("Both pending_change_id and approval_token are required.")
            return service.apply_approved_booking_action(
                pending_change_id=pending_change_id,
                approval_token=approval_token,
            )

        if action is None or reason is None:
            raise ValueError("An action and reason are required to create a request.")
        parsed_at = None
        if requested_at:
            try:
                parsed_at = datetime.fromisoformat(requested_at)
            except ValueError as exc:
                raise ValueError("requested_at must be an ISO 8601 datetime.") from exc
        return service.request_booking_action(action, parsed_at, reason)

    return server


def main() -> None:
    create_server().run(transport="stdio")


if __name__ == "__main__":
    main()
