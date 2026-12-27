"""Structural validation for consequential booking actions.

Business-state validation (booking ownership, status, date windows, and pending
requests) remains authoritative in HostelService. This guard rejects malformed
or unsupported model requests before they reach the service.
"""
from datetime import datetime
from typing import Literal

BookingAction = Literal["check_in", "check_out"]


class ActionGuard:
    ALLOWED_ACTIONS = frozenset({"check_in", "check_out"})

    @classmethod
    def validate_request(
        cls,
        action: str,
        reason: str,
        requested_at: str | None = None,
    ) -> datetime | None:
        if action not in cls.ALLOWED_ACTIONS:
            raise ValueError("Action must be check_in or check_out.")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("A non-empty reason is required.")

        if action == "check_out" and not requested_at:
            raise ValueError("A checkout date and time are required.")

        if requested_at is None:
            return None

        try:
            parsed = datetime.fromisoformat(requested_at)
        except (TypeError, ValueError) as exc:
            raise ValueError("requested_at must be an ISO 8601 datetime.") from exc

        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError("requested_at must include a timezone offset.")
        return parsed
