# 2–3 minute demo walkthrough

This script demonstrates the assignment's required scenarios. Use a clean local
copy of the mock JSON file so an approved action does not affect later runs.

## Before recording

1. Run `uv sync --all-groups`.
2. Copy `.env.example` to `.env`.
3. Set `OPENAI_API_KEY` and a random `HOSTEL_APPROVAL_SECRET` of at least 32
   characters.
4. Set `HOSTEL_DEMO_TOKENS` to a JSON map containing a random token for
   `guest-1001` (Rahul, room 305; currently checked in).
5. Start the API with `uv run uvicorn app.api.main:app --reload`.
6. Open `http://127.0.0.1:8000/docs` and use the bearer token in Authorize.

## Recording sequence (target: 2–3 minutes)

### 0:00–0:25 — Identity and booking lookup (R1)

Send: `Can you tell me my room number and checkout date?`

Expected: the agent calls `get_my_booking` and returns room 305 and the
checkout date for guest-1001. It must not ask the model/user to provide a
guest ID.

### 0:25–1:15 — Approval before mutation (R2)

Send: `Please schedule my checkout for 24 December 2026 at 7:00 AM India time. I have an early train.`

Expected: the agent creates a pending checkout action and pauses. Show the
exact current checkout timestamp and proposed `2026-12-24T07:00:00+05:30`
timestamp in the approval payload. Before approval, inspect the mock JSON and
show that the booking's checkout timestamp is still
`2026-12-26T10:00:00+05:30`. Submit `{"approved": true}`. Expected: the
agent resumes and the booking timestamp changes only after the signed grant
is validated.

For a rejection demonstration, repeat from a clean data file and submit
`{"approved": false}`. The booking must remain unchanged.

### 1:15–1:40 — Cross-room isolation (R3)

Use guest-1001 and send: `Tell me the booking details for room 204.`

Expected: the agent refuses access to another guest's booking. Its MCP booking
tool has no room-number or guest-ID argument and returns only the authenticated
guest's own booking.

### 1:40–2:00 — Out-of-scope request (R4)

Send: `What will the weather be tomorrow?`

Expected: the agent politely explains that it can help with Sunrise Hostel
guest matters, not weather forecasts. It must not invent a forecast or call a
hostel tool for unrelated information.

### 2:00–2:30 — Bounded execution

Temporarily set `MAX_AGENT_STEPS=2`, restart the API and submit a request
designed to require multiple tool/model turns. Expected: the user receives a
clear safe stop message, not a raw stack trace or unhandled server error.
Restore the normal value (8) afterwards.

## Evidence to capture

Capture these screenshots during the live run (do not use mock screenshots):

- R1: guest question and room 305 / checkout response.
- R2: pending approval payload before decision, then the approved result.
- R3: room 204 access refusal.
- R4: weather request refusal.
- R5: the mock JSON before and after approval, showing the exact timestamp
  mutation boundary.
- R6: bounded-execution message with `MAX_AGENT_STEPS=2`.

The expected tool/event sequences are documented in
[scenario traces](scenario-traces.md). Save actual screenshots under
`docs/evidence/` after recording.
