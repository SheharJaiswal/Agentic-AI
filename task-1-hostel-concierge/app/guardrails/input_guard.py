"""Validation for trusted identity and user-controlled conversation input."""

class InputGuard:
    """Reject missing trusted context and malformed conversation input."""

    MAX_MESSAGE_LENGTH = 4000

    @staticmethod
    def validate_guest_id(guest_id: str) -> str:
        if not isinstance(guest_id, str) or not guest_id.strip():
            raise ValueError("A trusted authenticated guest_id is required.")
        return guest_id.strip()

    @staticmethod
    def validate_session_id(session_id: str) -> str:
        if not isinstance(session_id, str) or not session_id.strip():
            raise ValueError("An authenticated session_id is required.")
        return session_id.strip()

    @classmethod
    def validate_message(cls, message: str) -> str:
        if not isinstance(message, str) or not message.strip():
            raise ValueError("A non-empty message is required.")
        if len(message) > cls.MAX_MESSAGE_LENGTH:
            raise ValueError(
                f"Message must not exceed {cls.MAX_MESSAGE_LENGTH} characters."
            )
        return message.strip()

    @staticmethod
    def validate_approval(approval: dict | bool | None) -> None:
        if approval is None:
            return
        if isinstance(approval, bool):
            return
        if not isinstance(approval, dict) or set(approval) != {"approved"}:
            raise ValueError("Approval must contain only an explicit 'approved' decision.")
        if not isinstance(approval["approved"], bool):
            raise ValueError("The approval decision must be a boolean.")
