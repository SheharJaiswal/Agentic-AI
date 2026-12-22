"""Bearer-token authentication for the mock hostel application."""
import json
import os
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_guest(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
) -> str:
    """Resolve a guest from server-configured tokens, never from request data."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Bearer authentication is required.")

    try:
        token_map = json.loads(os.getenv("HOSTEL_DEMO_TOKENS", "{}"))
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=500, detail="HOSTEL_DEMO_TOKENS is invalid.") from exc

    if not isinstance(token_map, dict):
        raise HTTPException(status_code=500, detail="HOSTEL_DEMO_TOKENS must be a JSON object.")

    token = credentials.credentials
    guest_id = token_map.get(token)
    if not isinstance(guest_id, str) or not guest_id.strip():
        raise HTTPException(status_code=401, detail="Invalid bearer token.")
    return guest_id
