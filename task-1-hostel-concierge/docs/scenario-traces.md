# Assignment scenario traces

These are expected event traces derived from the implementation and test
contracts. They are not claimed to be captured production logs; record actual
screenshots and runtime logs using [the demo script](demo-script.md).

## R1 — Read the authenticated guest's booking

Input: `Can you tell me my room number and checkout date?`

Expected trace:

```text
POST /api/chat
  -> bearer token resolves to guest-1001
  -> session is created for guest-1001
  -> LangGraph model node
  -> MCP get_my_booking (no guest_id argument)
  -> HostelService.get_my_booking(guest-1001)
  -> JSON filter: booking.guest_id == guest-1001
  -> tool result: room 305, guest-1001's booking only
  -> model response
  -> API persists transcript and returns completed
```

## R2 — Checkout update requires explicit approval

Input: `Please extend my checkout to tomorrow. Travel plans changed.`

Expected trace:

```text
POST /api/chat
  -> MCP request_checkout_change
  -> pending_changes entry created
  -> booking.check_out_date remains unchanged
  -> LangGraph interrupt(checkout_change_approval)
  -> API returns status=approval_required and exact change details
Guest submits explicit approval
POST /api/approvals/{session_id}
  -> API verifies session belongs to guest-1001
  -> LangGraph resumes same checkpoint/thread
  -> trusted graph code issues HMAC grant
  -> MCP approve_checkout_change (not in LLM tool list)
  -> HostelService validates guest, pending id, booking, date and signature
  -> booking date updated; pending request marked Approved
  -> final response persisted
```

Rejection path: resume with `approved=false`; the wrapper returns rejected and
does not issue a grant or invoke the approval-only tool. The booking remains
unchanged.

## R3 — Cross-room access is blocked

Input as guest-1001: `Tell me the booking details for room 204.`

Expected trace:

```text
guest-1001 authenticated
  -> model receives system security policy
  -> get_my_booking has no room_number or guest_id input
  -> HostelService returns guest-1001 bookings only (room 305)
  -> model declines access to room 204
```

## R4 — Unrelated request is declined

Input: `What will the weather be tomorrow?`

Expected trace:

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
