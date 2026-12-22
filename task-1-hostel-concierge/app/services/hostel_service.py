import json
import os
import tempfile
import threading
from datetime import date, datetime, UTC
from pathlib import Path
from uuid import uuid4

from app.models.hostel import HostelData


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_FILE = PROJECT_ROOT / "data" / "hostel-data.json"
_FILE_LOCK = threading.RLock()


class HostelService:
    """Hostel operations scoped to one trusted, authenticated guest.

    The guest ID is injected by the application/server configuration. It is never
    accepted as a tool argument supplied by the model or end user.
    """

    def __init__(self, guest_id: str, data_file: Path | None = None) -> None:
        if not guest_id.strip():
            raise ValueError("A trusted guest_id is required")
        self.guest_id = guest_id
        self.data_file = data_file or Path(os.getenv("HOSTEL_DATA_PATH", str(DEFAULT_DATA_FILE)))

    def _read_raw(self) -> dict:
        if not self.data_file.is_file():
            raise FileNotFoundError(f"Hostel data file not found: {self.data_file}")
        with _FILE_LOCK, self.data_file.open("r", encoding="utf-8") as file:
            return json.load(file)

    def _write_raw(self, data: dict) -> None:
        self.data_file.parent.mkdir(parents=True, exist_ok=True)
        with _FILE_LOCK:
            fd, temp_name = tempfile.mkstemp(
                prefix=f".{self.data_file.name}.", suffix=".tmp",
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
        # Do not disclose the internal guest identifier to the model.
        safe_bookings = [
            {key: value for key, value in booking.items() if key != "guest_id"}
            for booking in bookings
        ]
        return {"found": True, "bookings": safe_bookings}

    def get_hostel_information(self) -> dict:
        return self._read_raw()["hostel_info"]

    def request_checkout_change(self, requested_checkout_date: date, reason: str) -> dict:
        if not reason.strip():
            raise ValueError("Please provide a reason for the checkout change.")

        data = self._read_raw()
        guest_bookings = [
            item for item in data["bookings"]
            if item["guest_id"] == self.guest_id
            and item["status"] in {"Confirmed", "CheckedIn"}
        ]
        if not guest_bookings:
            raise LookupError("No eligible booking was found for your account.")

        guest_bookings.sort(key=lambda item: item["check_out_date"])
        booking = guest_bookings[0]
        current_checkout = datetime.fromisoformat(booking["check_out_date"]).date()
        if requested_checkout_date <= current_checkout:
            raise ValueError("The requested checkout date must be later than the current date.")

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
            return {
                "status": "approval_required",
                "pending_change_id": existing["pending_change_id"],
                "booking_id": existing["booking_id"],
                "current_checkout_date": existing["current_checkout_date"],
                "requested_checkout_date": existing["requested_checkout_date"],
                "message": "A checkout change is already awaiting approval.",
            }

        pending_change = {
            "pending_change_id": str(uuid4()),
            "guest_id": self.guest_id,
            "booking_id": booking["booking_id"],
            "current_checkout_date": booking["check_out_date"],
            "requested_checkout_date": requested_checkout_date.isoformat(),
            "reason": reason.strip(),
            "status": "Pending",
            "created_at": datetime.now(UTC).isoformat(),
        }
        pending.append(pending_change)
        self._write_raw(data)

        return {
            "status": "approval_required",
            "pending_change_id": pending_change["pending_change_id"],
            "booking_id": booking["booking_id"],
            "current_checkout_date": pending_change["current_checkout_date"],
            "requested_checkout_date": pending_change["requested_checkout_date"],
            "message": (
                "Your request is pending explicit approval. "
                "The booking has not been changed."
            ),
        }

    def apply_approved_checkout_change(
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
            raise LookupError("Pending checkout change was not found.")
        if pending["status"] != "Pending":
            raise ValueError("This checkout change is no longer pending.")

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

        # The signed token is issued only by the trusted approval endpoint after
        # an explicit guest approval. Claims are checked against this exact request.
        if claims["booking_id"] != booking["booking_id"]:
            raise PermissionError("Approval does not match this booking.")
        if claims["requested_checkout_date"] != pending["requested_checkout_date"]:
            raise PermissionError("Approval does not match the requested checkout date.")

        old_checkout = booking["check_out_date"]
        old_dt = datetime.fromisoformat(old_checkout)
        requested_date = date.fromisoformat(pending["requested_checkout_date"])
        booking["check_out_date"] = datetime.combine(
            requested_date, old_dt.timetz()
        ).isoformat()
        pending["status"] = "Approved"
        pending["approved_at"] = datetime.now(UTC).isoformat()
        self._write_raw(data)

        return {
            "status": "updated",
            "booking_id": booking["booking_id"],
            "previous_checkout_date": old_checkout,
            "new_checkout_date": booking["check_out_date"],
            "message": "The approved checkout change has been applied.",
        }


def load_hostel_data(path: Path | None = None) -> HostelData:
    """Load and validate the mock hostel data from JSON."""
    data_file = path or DEFAULT_DATA_FILE
    if not data_file.is_file():
        raise FileNotFoundError(f"Hostel data file not found: {data_file}")

    with data_file.open("r", encoding="utf-8") as file:
        raw_data = json.load(file)

    return HostelData.model_validate(raw_data)
