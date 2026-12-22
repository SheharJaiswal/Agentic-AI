# MCP tools and trust boundaries

The MCP server is started for one authenticated guest. The trusted host sets
`HOSTEL_GUEST_ID` before starting the server. The guest ID is not a tool
argument, so the model cannot change its identity by inventing an ID.

## Agent-available tools

| Tool | Effect |
|---|---|
| `get_my_booking` | Read only the authenticated guest's booking(s) |
| `hostel_information included in get_my_booking` | Read public hostel information |
| `request_booking_action` | Request check-in or checkout; creates a pending action only |

The booking-action tool accepts only `check_in` or `check_out`. Checkout
requests include an ISO 8601 timestamp with the exact requested time and
timezone. Ambiguous action requests must be clarified before the tool is called.

## Approval-only tool

`the application-only approval branch of request_booking_action` is registered on the MCP server for the trusted
application approval path. It must be excluded from the tools passed to the
LLM. After the guest explicitly approves the displayed action and timestamp,
trusted graph code issues a short-lived HMAC grant bound to the guest, pending
request, booking, action and exact timestamp. The application then invokes the
application-only approval branch with that grant.

A LangGraph interrupt is a pause/resume mechanism, not an authorization check.
The service validates the signed grant and pending request state before
changing booking data. Rejection does not issue a grant or call the approval
tool. Token issuance must remain in trusted application code and must never be
implemented as an agent-callable tool.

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

The server uses stdio transport. The LangGraph agent starts it as an MCP client
and exposes only the guest read tools and the approval-request tool to the LLM.
