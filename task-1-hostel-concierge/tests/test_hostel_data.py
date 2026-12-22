from app.services.hostel_service import load_hostel_data


def test_load_hostel_data() -> None:
    data = load_hostel_data()

    assert len(data.guests) == 6
    assert len(data.bookings) == 6
    assert data.hostel_info.name == "Sunrise Hostel"


def test_booking_guest_relationship() -> None:
    data = load_hostel_data()
    booking = next(item for item in data.bookings if item.booking_id == "BK-10001")

    assert booking.guest_id == "guest-1001"
    assert booking.room_number == "305"
