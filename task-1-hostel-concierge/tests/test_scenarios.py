import json
from datetime import date
from pathlib import Path

import pytest

from app.agent.prompts import SYSTEM_PROMPT
from app.services.hostel_service import HostelService, load_hostel_data


DATA_FILE = Path(__file__).resolve().parents[1] / "data" / "hostel-data.json"


def test_mock_data_covers_required_guest_lifecycle_states() -> None:
    data = load_hostel_data(DATA_FILE)
    assert len(data.guests) == 6
    statuses = {booking.status for booking in data.bookings}
    assert "CheckedOut" in statuses
    assert "NotArrived" in statuses
    assert "CheckedIn" in statuses


def test_room_305_guest_cannot_read_room_204_booking() -> None:
    service = HostelService("guest-1001", DATA_FILE)
    result = service.get_my_booking()

    assert result["found"] is True
    assert {booking["room_number"] for booking in result["bookings"]} == {"305"}
    assert "204" not in json.dumps(result)
    assert "guest-1002" not in json.dumps(result)


@pytest.mark.parametrize("guest_id", ["guest-1005", "guest-1006"])
def test_checked_out_or_not_arrived_guest_cannot_request_checkout(
    guest_id: str,
) -> None:
    service = HostelService(guest_id, DATA_FILE)

    with pytest.raises(LookupError):
        service.request_checkout_change(date(2027, 2, 1), "Change of plans")


def test_agent_prompt_declines_unrelated_requests_and_protects_other_rooms() -> None:
    prompt = SYSTEM_PROMPT.lower()
    assert "unrelated to sunrise hostel" in prompt
    assert "never ask the guest for their guest id or access another guest's booking" in prompt
    assert "never invent booking" in prompt
