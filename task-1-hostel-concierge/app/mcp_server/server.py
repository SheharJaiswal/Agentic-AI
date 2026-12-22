"""MCP server for Sunrise Hostel, scoped to trusted guest context."""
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
        """Read booking details for the authenticated guest only."""
        return service.get_my_booking()

    @server.tool()
    def get_hostel_information() -> dict:
        """Read public Sunrise Hostel information and check-in/out policies."""
        return service.get_hostel_information()

    @server.tool()
    def request_booking_action(
        action: Literal["check_in", "check_out"],
        reason: str,
        requested_at: str | None = None,
    ) -> dict:
        """Request a check-in or checkout action; never mutates without approval.

        For checkout, requested_at is required and must be an ISO 8601 datetime
        including the requested time and timezone. For check-in, omit it to use
        the current time or provide an ISO 8601 datetime.
        """
        parsed_at = None
        if requested_at:
            try:
                parsed_at = datetime.fromisoformat(requested_at)
            except ValueError as exc:
                raise ValueError(
                    "requested_at must be an ISO 8601 datetime."
                ) from exc
        return service.request_booking_action(action, parsed_at, reason)

    @server.tool()
    def approve_booking_action(
        pending_change_id: str,
        approval_token: str,
    ) -> dict:
        """Apply an action using a signed grant issued by trusted application code.

        This tool is not available to the LLM. The grant is issued only after
        explicit guest approval and is bound to the guest, booking, action and
        exact requested timestamp.
        """
        return service.apply_approved_booking_action(
            pending_change_id=pending_change_id,
            approval_token=approval_token,
        )

    return server


def main() -> None:
    create_server().run(transport="stdio")


if __name__ == "__main__":
    main()
