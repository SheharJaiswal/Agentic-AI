# Architecture decisions

## ADR-001: LangGraph orchestrates one concierge agent

The application uses one LangGraph graph as its single concierge agent. Graph nodes
manage the model/tool loop, while MCP exposes hostel capabilities as tools.

## ADR-002: MCP is a real protocol boundary

The agent connects to an independently running MCP server. It must not bypass MCP
and directly invoke hostel repository operations.

## ADR-003: Trusted guest context

The API obtains guest identity from the authenticated session and passes it through
server-controlled graph state. The model cannot choose or override the guest identity.

## ADR-004: Approval is enforced by the action service

LangGraph interrupts the workflow to collect human approval. The action service also
validates a server-side approval record bound to the guest, booking, and exact change.
A client-supplied boolean or model statement is never sufficient authorization.

## ADR-005: JSON mock persistence

A local JSON file is the assignment's source of hostel and booking data. The service
layer isolates file access so it can be replaced without changing agent/tool contracts.

## ADR-006: Bounded execution

The graph has a configured recursion/step limit and returns a controlled response if
the limit is reached.
