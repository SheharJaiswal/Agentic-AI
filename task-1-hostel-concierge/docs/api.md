# FastAPI integration

The HTTP API uses an opaque bearer token mapped to a mock guest identity by
server-side configuration. The caller cannot submit or override `guest_id`.

## Configure demo credentials

Set `HOSTEL_DEMO_TOKENS` to a JSON object mapping random opaque tokens to
mock guest IDs. For example, in PowerShell:

```powershell
$env:HOSTEL_DEMO_TOKENS = '{"paste-a-long-random-token-here":"guest-1001"}'
$env:HOSTEL_APPROVAL_SECRET = 'replace-with-a-random-secret-of-at-least-32-characters'
$env:OPENAI_API_KEY = 'your-openai-api-key'
uv run uvicorn app.api.main:app --reload
```

Use a cryptographically random token, not the guest ID itself. This static
mapping is a local assignment/demo authentication adapter, not a production
identity provider. In production, replace it with validated OIDC/JWT claims
from the hostel's identity provider and keep the guest identifier in the
verified server-side principal.

## Endpoints

All endpoints except `GET /health` require
`Authorization: Bearer <opaque-token>`.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Liveness check |
| POST | `/api/chat` | Start or continue a conversation |
| GET | `/api/conversations/{session_id}` | Read the authenticated guest's conversation |
| POST | `/api/approvals/{session_id}` | Approve or reject the exact pending booking action request |

### Start a conversation

```http
POST /api/chat
Authorization: Bearer paste-a-long-random-token-here
Content-Type: application/json

{"message":"Can you tell me my booking details?"}
```

The API creates a server-generated session ID. Pass that ID on subsequent
chat requests:

```json
{"session_id":"<returned-session-id>","message":"What time is breakfast?"}
```

### Human approval

When a check-in/checkout action needs approval, the chat response has
`status: "approval_required"` and an `approval` object containing the
current booking value, requested timestamp, and reason. Render those exact details and ask
the guest to choose. Submit the explicit choice:

```http
POST /api/approvals/<session-id>
Authorization: Bearer paste-a-long-random-token-here
Content-Type: application/json

{"approved":true}
```

Use `false` to reject. A conversation with a pending approval cannot accept
another chat message until the guest has decided. Session ownership is checked
against the authenticated guest for every read, chat, and approval operation.

## Persistence

- LangGraph conversation checkpoints: `CHECKPOINT_DB`
- API session ownership and transcript metadata: `API_SESSION_DB`

Both default to SQLite files under `data/`. Keep these files private and
back them up if retaining conversations is required. The mock data and demo
token map are not intended for real guest data or production deployment.
