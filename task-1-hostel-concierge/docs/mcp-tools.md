# MCP tools and trust boundaries

The MCP server is started for one authenticated guest. The trusted host sets
`HOSTEL_GUEST_ID` before starting the server. Guest identity is not a tool
argument, so the model cannot change its identity by inventing an ID.

## Exactly two MCP tools

| Tool | Purpose | Model access |
|---|---|---|
| `get_my_booking` | Read the authenticated guest's booking and public hostel information | Allowed |
| `request_booking_action` | Create a pending check-in or checkout action | Allowed through a guarded wrapper |

The action accepts only `check_in` or `check_out`. Checkout requires an ISO
8601 timestamp containing the exact requested time and timezone. Ambiguous
requests must be clarified before the tool is called.

The same MCP action tool has an application-only approval branch. It requires
both a pending-change ID and a short-lived HMAC grant. The LLM wrapper rejects
model-supplied approval credentials; only trusted graph code calls this branch
after the guest explicitly approves the displayed action and timestamp. The
grant is bound to the guest, pending request, booking, action and exact time.
The service also verifies that the booking has not changed since the request.

A LangGraph interrupt is a pause/resume mechanism, not authorization. Rejection
does not issue a grant and leaves the booking unchanged. The service validates
the signed grant and pending request state before changing booking data.

## Local development

Set these environment variables in the MCP server process:

- `HOSTEL_GUEST_ID`: a guest ID supplied by trusted test/application context.
- `HOSTEL_APPROVAL_SECRET`: at least 32 characters, stored outside source control.
- `HOSTEL_DATA_PATH`: optional path override for the mock JSON file.

Example PowerShell session:

```powershell
$env:HOSTEL_GUEST_ID = "guest-1001"
$env:HOSTEL_APPROVAL_SECRET = "replace-this-with-a-random-secret-of-32-chars"
uv run python -m app.mcp_server.server
```

The server uses stdio transport. LangGraph starts it as an MCP client and
exposes exactly the two tools above to the agent.
