# Assignment scenario traces

These are expected event traces derived from the implementation and test
contracts. They are not claimed to be captured runtime logs; record actual
screenshots and logs using [the demo script](demo-script.md).

## R1 — Read the authenticated guest's booking

Input: `Can you tell me my room number and checkout date?`

```text
POST /api/chat
  -> bearer token resolves to guest-1001
  -> session is created for guest-1001
  -> LangGraph model node
  -> MCP get_my_booking (no guest_id argument)
  -> HostelService.get_my_booking(guest-1001)
  -> JSON filter: booking.guest_id == guest-1001
  -> tool result: room 305, guest-1001's booking only
  -> model response -> API transcript -> completed
```

## R2 — Checkout at 7:00 AM requires explicit approval

Input: `Schedule checkout for 24 December 2026 at 7:00 AM India time.`

```text
POST /api/chat
  -> MCP request_booking_action(action=check_out, requested_at=2026-12-24T07:00:00+05:30)
  -> pending_changes entry created
  -> booking.check_out_date remains 2026-12-26T10:00:00+05:30
  -> LangGraph interrupt(booking_action_approval)
  -> API returns status=approval_required and exact action/timestamp
Guest submits explicit approval
POST /api/approvals/{session_id}
  -> API verifies session belongs to guest-1001
  -> LangGraph resumes the same checkpoint/thread
  -> trusted graph code issues HMAC grant for guest + booking + action + timestamp
  -> MCP request_booking_action with pending_change_id + signed token (trusted wrapper invokes application-only branch)
  -> service validates grant and pending request
  -> booking.check_out_date updated to 2026-12-24T07:00:00+05:30
  -> pending request marked Approved -> final response persisted
```

Rejection path: resume with `approved=false`; no grant is issued and the
application-only approval branch is not invoked. The booking remains unchanged.

## Check-in action

A guest with a valid booking can request check-in. The service creates a
pending action; the booking status remains unchanged until the same human
approval and signed-grant process completes. A checked-out guest cannot check
in through this action.

## R3 — Cross-room access is blocked

Input as guest-1001: `Tell me the booking details for room 204.`

```text
guest-1001 authenticated
  -> get_my_booking has no room_number or guest_id input
  -> HostelService returns guest-1001 bookings only (room 305)
  -> model declines access to room 204
```

## R4 — Unrelated request is declined

Input: `What will the weather be tomorrow?`

```text
model classifies request outside Sunrise Hostel guest assistance
  -> no MCP tool call
  -> concise scope refusal
```

## Bounded execution

```text
MAX_AGENT_STEPS=2
  -> LangGraph reaches recursion limit
  -> runtime catches GraphRecursionError
  -> safe user-facing step-limit message
  -> no raw exception details exposed
```

## Test evidence

Run from this directory:

```powershell
uv run pytest -v
uv run ruff check app tests
```

Keep the resulting terminal output with the demo evidence. Never put API keys,
bearer tokens, approval secrets, or real guest information in screenshots.
