import json
from datetime import date
from pathlib import Path

import pytest

from app.mcp_server.approval import issue_approval_token
from app.services.hostel_service import HostelService


@pytest.fixture
def data_file(tmp_path: Path) -> Path:
    source = Path(__file__).resolve().parents[1] / "data" / "hostel-data.json"
    data = json.loads(source.read_text(encoding="utf-8"))
    data["pending_changes"] = []
    target = tmp_path / "hostel-data.json"
    target.write_text(json.dumps(data), encoding="utf-8")
    return target


def test_booking_is_scoped_to_authenticated_guest(data_file: Path) -> None:
    rahul = HostelService("guest-1001", data_file)
    priya = HostelService("guest-1002", data_file)

    assert rahul.get_my_booking()["bookings"][0]["room_number"] == "305"
    assert priya.get_my_booking()["bookings"][0]["room_number"] == "204"
    assert "guest_id" not in rahul.get_my_booking()["bookings"][0]


def test_checkout_request_does_not_change_booking(data_file: Path) -> None:
    service = HostelService("guest-1003", data_file)

    result = service.request_checkout_change(
        date(2026, 12, 26), "Travel plans changed"
    )
    assert result["status"] == "approval_required"

    raw = json.loads(data_file.read_text(encoding="utf-8"))
    booking = next(item for item in raw["bookings"] if item["booking_id"] == "BK-10003")
    assert booking["check_out_date"] == "2026-12-24T10:00:00+05:30"
    assert raw["pending_changes"][0]["status"] == "Pending"


def test_checkout_change_requires_valid_approval(data_file: Path, monkeypatch) -> None:
    monkeypatch.setenv("HOSTEL_APPROVAL_SECRET", "test-secret-that-is-at-least-32-chars")
    service = HostelService("guest-1003", data_file)
    request = service.request_checkout_change(
        date(2026, 12, 26), "Travel plans changed"
    )

    with pytest.raises(PermissionError):
        service.apply_approved_checkout_change(
            request["pending_change_id"], "not-a-valid-token"
        )

    token = issue_approval_token(
        guest_id="guest-1003",
        pending_change_id=request["pending_change_id"],
        booking_id="BK-10003",
        requested_checkout_date="2026-12-26",
    )
    result = service.apply_approved_checkout_change(
        request["pending_change_id"], token
    )

    assert result["status"] == "updated"
    raw = json.loads(data_file.read_text(encoding="utf-8"))
    booking = next(item for item in raw["bookings"] if item["booking_id"] == "BK-10003")
    assert booking["check_out_date"].startswith("2026-12-26")
