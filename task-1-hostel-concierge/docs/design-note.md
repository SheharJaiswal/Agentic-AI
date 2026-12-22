# Design note — Sunrise Hostel Concierge

## Design goal

The application is intentionally a single-agent system. One LangGraph agent
handles guest conversation, decides when a tool is needed, and interprets tool
results. The hostel domain is mocked; the design demonstrates agent orchestration
and safe action execution rather than a real property-management integration.

## Component choices

FastAPI provides the authenticated HTTP boundary. It resolves an opaque bearer
token to a guest identity from server-side configuration and checks conversation
ownership on every read, chat and approval request. LangGraph manages the model /
tool loop, conversation checkpoint and human-in-the-loop pause. The MCP Python
server is a separate stdio process, so the agent accesses hostel capabilities
through a protocol boundary instead of calling the data service directly.
Pydantic validates the mock data and API contracts. JSON keeps the assignment
self-contained; SQLite persists API session metadata and LangGraph state.

## Trust and action safety

The guest ID is injected into the MCP process by trusted API code and is never
an LLM tool argument. Booking lookup filters by that identity, so a guest cannot
select another room. Read-only hostel information is separate from booking
actions. A check-in or checkout request creates a pending record and interrupts
the graph. The API displays the exact action and timestamp and waits for the
guest's decision. Only after explicit approval does trusted graph code issue a
short-lived HMAC grant bound to the guest, booking, action and requested time.
The application-only approval branch of the same MCP action tool is not exposed to the model, and the service validates
the grant and current booking state before mutation. Rejection leaves the booking
unchanged.

## Trade-offs and limits

JSON plus a process-level lock is adequate for a small fictional demo, not
concurrent production writes. The static bearer-token map is a demo identity
adapter, not an OIDC implementation. A production system would use verified
identity claims, transactional persistence, audit events, rate limits and
centralized secret management. Agent execution is bounded by a configurable
LangGraph recursion limit and fails with a user-safe message.
