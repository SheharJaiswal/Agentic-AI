"""MCP server for Sunrise Hostel.

Run with: uv run python -m app.mcp_server.server

The server is scoped to one authenticated guest using HOSTEL_GUEST_ID supplied
by trusted application/server configuration. Do not take guest_id as a tool
argument. The agent-facing MCP tool allowlist must exclude
approve_checkout_change; that operation is called only by trusted API code
after the guest explicitly approves.
"""
import os
from datetime import date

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
        """Get booking details for the authenticated guest only."""
        return service.get_my_booking()

    @server.tool()
    def get_hostel_information() -> dict:
        """Get public Sunrise Hostel information, including check-in/out times."""
        return service.get_hostel_information()

    @server.tool()
    def request_checkout_change(
        requested_checkout_date: str,
        reason: str,
    ) -> dict:
        """Request a later checkout date. This creates a pending request only.

        It does not modify the booking. The guest must explicitly approve the
        exact requested change through the application before it can be applied.
        requested_checkout_date must use YYYY-MM-DD format.
        """
        try:
            parsed_date = date.fromisoformat(requested_checkout_date)
        except ValueError as exc:
            raise ValueError("requested_checkout_date must use YYYY-MM-DD format.") from exc
        return service.request_checkout_change(parsed_date, reason)

    @server.tool()
    def approve_checkout_change(
        pending_change_id: str,
        approval_token: str,
    ) -> dict:
        """Apply a checkout change using a short-lived, server-issued approval grant.

        This tool is reserved for the trusted application approval flow. Do not
        expose it to the LLM's tool list. The token is issued only after explicit
        approval and is bound to the guest and exact pending change.
        """
        return service.apply_approved_checkout_change(
            pending_change_id=pending_change_id,
            approval_token=approval_token,
        )

    return server


def main() -> None:
    create_server().run(transport="stdio")


if __name__ == "__main__":
    main()
