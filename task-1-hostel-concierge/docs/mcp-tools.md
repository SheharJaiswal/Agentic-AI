# MCP tools and trust boundaries

The MCP server is started for one authenticated guest. The trusted host sets
`HOSTEL_GUEST_ID` before starting the server. The guest ID is not a tool argument,
so the model cannot change its identity by inventing an ID.

## Agent-available tools

| Tool | Effect |
|---|---|
| `get_my_booking` | Read only the current guest's booking(s) |
| `get_hostel_information` | Read public hostel information |
| `request_checkout_change` | Create a pending request; does not update a booking |

## Approval-only tool

`approve_checkout_change` is registered on the MCP server for the trusted
application approval path. It must be excluded from the tools passed to the LLM.
After the guest explicitly approves a displayed pending change, trusted API code
issues a short-lived HMAC-signed grant bound to the guest, pending request,
booking, and requested checkout date. The application then invokes the approval
tool with that grant.

A LangGraph interrupt is a pause/resume mechanism, not an authorization check.
The service validates the signed grant and request state before changing data.
Token issuance must remain in trusted application code and must never be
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

The server uses stdio transport. The next milestone connects LangGraph as an
MCP client and exposes only the three agent-available tools to the model.
