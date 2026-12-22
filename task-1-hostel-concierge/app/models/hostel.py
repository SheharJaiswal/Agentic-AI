from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


class Guest(BaseModel):
    guest_id: str
    name: str
    email: EmailStr
    phone: str


class Booking(BaseModel):
    booking_id: str
    guest_id: str
    room_number: str
    room_type: str
    status: str
    check_in_date: datetime
    check_out_date: datetime
    number_of_guests: int = Field(ge=1)


class HostelInfo(BaseModel):
    name: str
    check_in_time: str
    check_out_time: str
    address: str
    contact_number: str


class HostelData(BaseModel):
    guests: list[Guest]
    bookings: list[Booking]
    hostel_info: HostelInfo
