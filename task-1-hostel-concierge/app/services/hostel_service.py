"""Guest-scoped hostel operations over the fictional JSON data store."""
import json
import os
import tempfile
import threading
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Literal
from uuid import uuid4

from app.models.hostel import HostelData


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_FILE = PROJECT_ROOT / "data" / "hostel-data.json"
_FILE_LOCK = threading.RLock()
BookingAction = Literal["check_in", "check_out"]


class HostelService:
    """Hostel operations scoped to one trusted, authenticated guest."""

    def __init__(self, guest_id: str, data_file: Path | None = None) -> None:
        if not guest_id.strip():
            raise ValueError("A trusted guest_id is required")
        self.guest_id = guest_id
        self.data_file = data_file or Path(
            os.getenv("HOSTEL_DATA_PATH", str(DEFAULT_DATA_FILE))
        )

    def _read_raw(self) -> dict:
        if not self.data_file.is_file():
            raise FileNotFoundError(f"Hostel data file not found: {self.data_file}")
        with _FILE_LOCK, self.data_file.open("r", encoding="utf-8") as file:
            return json.load(file)

    def _write_raw(self, data: dict) -> None:
        self.data_file.parent.mkdir(parents=True, exist_ok=True)
        with _FILE_LOCK:
            fd, temp_name = tempfile.mkstemp(
                prefix=f".{self.data_file.name}.",
                suffix=".tmp",
                dir=self.data_file.parent,
            )
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as file:
                    json.dump(data, file, indent=2)
                    file.write("\n")
                os.replace(temp_name, self.data_file)
            finally:
                if os.path.exists(temp_name):
                    os.unlink(temp_name)

    def get_my_booking(self) -> dict:
        data = self._read_raw()
        bookings = [
            booking for booking in data["bookings"]
            if booking["guest_id"] == self.guest_id
        ]
        if not bookings:
            return {"found": False, "message": "No booking was found for your account."}
        bookings.sort(key=lambda item: item["check_in_date"], reverse=True)
        safe_bookings = [
            {key: value for key, value in booking.items() if key != "guest_id"}
            for booking in bookings
        ]
        return {
            "found": True,
            "bookings": safe_bookings,
            "hostel_information": data["hostel_info"],
        }

    def get_hostel_information(self) -> dict:
        return self._read_raw()["hostel_info"]

    def request_booking_action(
        self,
        action: BookingAction,
        requested_at: datetime | None,
        reason: str,
    ) -> dict:
        """Create a pending check-in or checkout request without mutating booking."""
        if action not in {"check_in", "check_out"}:
            raise ValueError("Action must be check_in or check_out.")
        if not reason.strip():
            raise ValueError("Please provide a reason for the booking action.")

        data = self._read_raw()
        if action == "check_in":
            eligible_statuses = {"Confirmed", "NotArrived"}
        else:
            eligible_statuses = {"CheckedIn"}
        bookings = [
            item for item in data["bookings"]
            if item["guest_id"] == self.guest_id
            and item["status"] in eligible_statuses
        ]
        if not bookings:
            raise LookupError("No eligible booking was found for this action.")

        bookings.sort(key=lambda item: item["check_in_date"])
        booking = bookings[0]
        current_check_in = datetime.fromisoformat(booking["check_in_date"])
        current_check_out = datetime.fromisoformat(booking["check_out_date"])

        generated_checkin_time = requested_at is None
        if requested_at is None:
            if action == "check_out":
                raise ValueError("A checkout date and time are required.")
            requested_at = datetime.now(current_check_in.tzinfo)

        if requested_at.tzinfo is None and current_check_in.tzinfo is not None:
            requested_at = requested_at.replace(tzinfo=current_check_in.tzinfo)
        if action == "check_in":
            now = datetime.now(requested_at.tzinfo)
            if requested_at > now:
                raise ValueError("Check-in can only be completed at the current time.")
            if requested_at < current_check_in or requested_at >= current_check_out:
                raise ValueError("The requested check-in time is outside the booking window.")
        else:
            now = datetime.now(requested_at.tzinfo)
            if requested_at <= now:
                raise ValueError("The requested checkout time must be in the future.")
            if requested_at <= current_check_in:
                raise ValueError("Checkout must be after the booking check-in time.")

        pending = data.setdefault("pending_changes", [])
        existing = next(
            (
                item for item in pending
                if item["guest_id"] == self.guest_id
                and item["booking_id"] == booking["booking_id"]
                and item["status"] == "Pending"
            ),
            None,
        )
        if existing:
            if (
                existing["action"] != action
                or (
                    not generated_checkin_time
                    and existing["requested_at"] != requested_at.isoformat()
                )
            ):
                raise ValueError("Another booking action is already awaiting approval.")
            return self._pending_result(existing)

        pending_change = {
            "pending_change_id": str(uuid4()),
            "guest_id": self.guest_id,
            "booking_id": booking["booking_id"],
            "action": action,
            "requested_at": requested_at.isoformat(),
            "previous_status": booking["status"],
            "reason": reason.strip(),
            "status": "Pending",
            "created_at": datetime.now(UTC).isoformat(),
        }
        pending.append(pending_change)
        self._write_raw(data)
        return self._pending_result(pending_change)

    @staticmethod
    def _pending_result(pending: dict) -> dict:
        return {
            "status": "approval_required",
            "pending_change_id": pending["pending_change_id"],
            "booking_id": pending["booking_id"],
            "action": pending["action"],
            "requested_at": pending["requested_at"],
            "reason": pending["reason"],
            "message": "The booking has not been changed. Explicit guest approval is required.",
        }

    def apply_approved_booking_action(
        self, pending_change_id: str, approval_token: str
    ) -> dict:
        from app.mcp_server.approval import verify_approval_token

        claims = verify_approval_token(
            approval_token,
            expected_guest_id=self.guest_id,
            expected_pending_change_id=pending_change_id,
        )
        data = self._read_raw()
        pending = next(
            (
                item for item in data.get("pending_changes", [])
                if item["pending_change_id"] == pending_change_id
                and item["guest_id"] == self.guest_id
            ),
            None,
        )
        if not pending:
            raise LookupError("Pending booking action was not found.")
        if pending["status"] != "Pending":
            raise ValueError("This booking action is no longer pending.")

        booking = next(
            (
                item for item in data["bookings"]
                if item["booking_id"] == pending["booking_id"]
                and item["guest_id"] == self.guest_id
            ),
            None,
        )
        if not booking:
            raise LookupError("The booking associated with this request was not found.")

        if booking["status"] != pending["previous_status"]:
            raise ValueError("The booking changed after this action was requested.")

        requested_at = pending["requested_at"]
        token_requested_at = claims.get("requested_at")
        legacy_date_matches = (
            token_requested_at is None
            and claims.get("requested_checkout_date")
            == datetime.fromisoformat(requested_at).date().isoformat()
            and pending["action"] == "check_out"
        )
        if (
            claims.get("booking_id") != booking["booking_id"]
            or claims.get("action", "check_out") != pending["action"]
            or (token_requested_at != requested_at and not legacy_date_matches)
        ):
            raise PermissionError("Approval does not match the exact pending action.")

        action = pending["action"]
        previous_status = booking["status"]
        if action == "check_in":
            booking["check_in_date"] = requested_at
            booking["status"] = "CheckedIn"
        elif action == "check_out":
            booking["check_out_date"] = requested_at
            if datetime.fromisoformat(requested_at) <= datetime.now(
                datetime.fromisoformat(requested_at).tzinfo
            ):
                booking["status"] = "CheckedOut"
        else:
            raise ValueError("Unsupported pending booking action.")

        pending["status"] = "Approved"
        pending["approved_at"] = datetime.now(UTC).isoformat()
        self._write_raw(data)
        return {
            "status": "updated",
            "action": action,
            "booking_id": booking["booking_id"],
            "previous_status": previous_status,
            "new_status": booking["status"],
            "requested_at": requested_at,
            "message": f"The approved {action.replace('_', ' ')} action has been applied.",
        }

    # Backward-compatible service methods retained for earlier checkout tests.
    def request_checkout_change(
        self, requested_checkout_date: date | datetime, reason: str
    ) -> dict:
        data = self._read_raw()
        eligible = [
            item for item in data["bookings"]
            if item["guest_id"] == self.guest_id and item["status"] == "CheckedIn"
        ]
        if not eligible:
            raise LookupError("No eligible booking was found for your account.")
        eligible.sort(key=lambda item: item["check_out_date"])
        old_checkout = datetime.fromisoformat(eligible[0]["check_out_date"])
        requested_at = (
            requested_checkout_date
            if isinstance(requested_checkout_date, datetime)
            else datetime.combine(requested_checkout_date, old_checkout.timetz())
        )
        result = self.request_booking_action("check_out", requested_at, reason)
        return {
            **result,
            "current_checkout_date": old_checkout.isoformat(),
            "requested_checkout_date": requested_at.date().isoformat(),
        }

    def apply_approved_checkout_change(
        self, pending_change_id: str, approval_token: str
    ) -> dict:
        return self.apply_approved_booking_action(pending_change_id, approval_token)


def load_hostel_data(path: Path | None = None) -> HostelData:
    """Load and validate the mock hostel data from JSON."""
    data_file = path or DEFAULT_DATA_FILE
    if not data_file.is_file():
        raise FileNotFoundError(f"Hostel data file not found: {data_file}")
    with data_file.open("r", encoding="utf-8") as file:
        raw_data = json.load(file)
    return HostelData.model_validate(raw_data)
