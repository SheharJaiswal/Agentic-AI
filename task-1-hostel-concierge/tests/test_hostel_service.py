import json
from datetime import datetime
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


def test_checkout_action_keeps_exact_time_and_waits_for_approval(
    data_file: Path, monkeypatch
) -> None:
    monkeypatch.setenv("HOSTEL_APPROVAL_SECRET", "test-secret-that-is-at-least-32-chars")
    service = HostelService("guest-1001", data_file)
    requested_at = "2026-12-24T07:00:00+05:30"
    request = service.request_booking_action(
        "check_out",
        datetime.fromisoformat(requested_at),
        "Early train",
    )

    raw = json.loads(data_file.read_text(encoding="utf-8"))
    booking = next(item for item in raw["bookings"] if item["guest_id"] == "guest-1001")
    assert request["status"] == "approval_required"
    assert request["requested_at"] == requested_at
    assert booking["check_out_date"] == "2026-12-26T10:00:00+05:30"

    token = issue_approval_token(
        guest_id="guest-1001",
        pending_change_id=request["pending_change_id"],
        booking_id="BK-10001",
        action="check_out",
        requested_at=requested_at,
    )
    result = service.apply_approved_booking_action(
        request["pending_change_id"], token
    )
    updated = json.loads(data_file.read_text(encoding="utf-8"))
    booking = next(item for item in updated["bookings"] if item["guest_id"] == "guest-1001")

    assert result["status"] == "updated"
    assert booking["check_out_date"] == requested_at


def test_checkin_action_also_requires_signed_approval(
    data_file: Path, monkeypatch
) -> None:
    monkeypatch.setenv("HOSTEL_APPROVAL_SECRET", "test-secret-that-is-at-least-32-chars")
    service = HostelService("guest-1004", data_file)
    booking_start = datetime.fromisoformat("2026-12-20T12:00:00+05:30")
    requested_at = datetime.now(booking_start.tzinfo).isoformat()
    request = service.request_booking_action(
        "check_in",
        datetime.fromisoformat(requested_at),
        "Guest has arrived",
    )

    before = json.loads(data_file.read_text(encoding="utf-8"))
    booking = next(item for item in before["bookings"] if item["guest_id"] == "guest-1004")
    assert booking["status"] == "Confirmed"

    token = issue_approval_token(
        guest_id="guest-1004",
        pending_change_id=request["pending_change_id"],
        booking_id="BK-10004",
        action="check_in",
        requested_at=requested_at,
    )
    service.apply_approved_booking_action(request["pending_change_id"], token)

    after = json.loads(data_file.read_text(encoding="utf-8"))
    booking = next(item for item in after["bookings"] if item["guest_id"] == "guest-1004")
    assert booking["status"] == "CheckedIn"
    assert booking["check_in_date"] == requested_at


def test_invalid_action_is_rejected(data_file: Path) -> None:
    service = HostelService("guest-1001", data_file)
    with pytest.raises(ValueError, match="Action must be check_in or check_out"):
        service.request_booking_action("cancel", None, "No longer needed")

def test_checkin_pending_request_is_idempotent_when_graph_resumes(
    data_file: Path,
) -> None:
    service = HostelService("guest-1004", data_file)

    first = service.request_booking_action("check_in", None, "Guest has arrived")
    resumed = service.request_booking_action("check_in", None, "Guest has arrived")

    assert resumed["pending_change_id"] == first["pending_change_id"]
    raw = json.loads(data_file.read_text(encoding="utf-8"))
    assert len(raw["pending_changes"]) == 1

