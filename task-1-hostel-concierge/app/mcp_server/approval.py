"""Signed grants for consequential booking actions.

Only trusted application code may issue a grant, and only after the guest has
explicitly approved the exact pending action. Never expose grant issuance as a
model-callable tool.
"""
import base64
import hashlib
import hmac
import json
import os
import time


def _secret() -> bytes:
    value = os.getenv("HOSTEL_APPROVAL_SECRET", "")
    if len(value.encode("utf-8")) < 32:
        raise RuntimeError("HOSTEL_APPROVAL_SECRET must contain at least 32 characters.")
    return value.encode("utf-8")


def issue_approval_token(
    *,
    guest_id: str,
    pending_change_id: str,
    booking_id: str,
    action: str = "check_out",
    requested_at: str | None = None,
    requested_checkout_date: str | None = None,
    expires_in_seconds: int = 300,
) -> str:
    """Create a short-lived grant; call only after explicit human approval.

    requested_checkout_date is retained for compatibility with the original
    checkout-only service tests. New booking actions bind action + requested_at.
    """
    payload = {
        "guest_id": guest_id,
        "pending_change_id": pending_change_id,
        "booking_id": booking_id,
        "action": action,
        "requested_at": requested_at,
        "requested_checkout_date": requested_checkout_date,
        "exp": int(time.time()) + expires_in_seconds,
    }
    encoded = base64.urlsafe_b64encode(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    ).rstrip(b"=").decode("ascii")
    signature = hmac.new(_secret(), encoded.encode("ascii"), hashlib.sha256).digest()
    signed = base64.urlsafe_b64encode(signature).rstrip(b"=").decode("ascii")
    return f"{encoded}.{signed}"


def verify_approval_token(
    token: str,
    *,
    expected_guest_id: str,
    expected_pending_change_id: str,
) -> dict:
    try:
        encoded, supplied_signature = token.split(".", maxsplit=1)
        expected_signature = base64.urlsafe_b64encode(
            hmac.new(_secret(), encoded.encode("ascii"), hashlib.sha256).digest()
        ).rstrip(b"=").decode("ascii")
        if not hmac.compare_digest(supplied_signature, expected_signature):
            raise PermissionError("Invalid approval token signature.")
        padded = encoded + "=" * (-len(encoded) % 4)
        claims = json.loads(base64.urlsafe_b64decode(padded))
    except (ValueError, json.JSONDecodeError) as exc:
        raise PermissionError("Invalid approval token.") from exc

    if claims.get("exp", 0) < int(time.time()):
        raise PermissionError("Approval has expired.")
    if claims.get("guest_id") != expected_guest_id:
        raise PermissionError("Approval belongs to another guest.")
    if claims.get("pending_change_id") != expected_pending_change_id:
        raise PermissionError("Approval does not match this booking action.")
    return claims
