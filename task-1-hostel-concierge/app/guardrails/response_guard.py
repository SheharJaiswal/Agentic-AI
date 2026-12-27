"""Guest-facing response checks; internal tool metadata must not be exposed."""

class ResponseGuard:
    FORBIDDEN_RESPONSE_MARKERS = (
        "approval_token",
        "HOSTEL_APPROVAL_SECRET",
        "pending_change_id",
    )

    @classmethod
    def validate_guest_reply(cls, reply: str | None) -> str | None:
        if reply is None:
            return None
        if not isinstance(reply, str):
            raise TypeError("Guest-facing reply must be text.")
        lowered = reply.lower()
        if any(marker.lower() in lowered for marker in cls.FORBIDDEN_RESPONSE_MARKERS):
            raise ValueError("The response contains internal approval metadata.")
        return reply
