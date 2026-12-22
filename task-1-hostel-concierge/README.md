# Task 1 — Sunrise Hostel Concierge

A single AI concierge agent for a fictional hostel. The application demonstrates an agent tool-calling loop, MCP-hosted tools, application-provided guest context, human approval for a consequential action, and bounded execution.

## Technology

- Python 3.12, FastAPI, LangGraph, LangChain OpenAI integration
- MCP Python SDK (stdio transport)
- Pydantic, JSON mock data, SQLite LangGraph checkpointer
- Pytest and Ruff

## Architecture

```text
Authenticated Guest / Chat UI
          |
          v
      FastAPI API
          | Injects trusted guest_id and session_id
          v
    LangGraph Concierge
          | MCP client
          v
     MCP Tool Server
       |        |
       v        v
  Read tools  Checkout request / approval tools
       |        |
       +----+---+
            v
      JSON mock data

LangGraph state/checkpointing stores conversation progress. A human approval gate
pauses a pending checkout change; the action service independently validates a
signed approval grant before applying the update.
```

## Project layout

```text
task-1-hostel-concierge/
├── app/
│   ├── api/
│   ├── agent/
│   ├── core/
│   ├── mcp_server/
│   │   ├── approval.py
│   │   └── server.py
│   ├── models/
│   └── services/
├── data/
├── docs/
├── tests/
├── .env.example
└── pyproject.toml
```

## Setup

Install Python 3.12 and uv, then:

```powershell
cd task-1-hostel-concierge
uv sync --all-groups
Copy-Item .env.example .env
```

Edit `.env` and set a strong random `HOSTEL_APPROVAL_SECRET` (at least 32
characters). Never commit real secrets.

## Run the MCP server locally

For this development milestone, the MCP server is scoped to one guest using
trusted process configuration. The guest ID is deliberately not an MCP tool
argument. In the integrated application, the API will supply identity from its
authenticated session and create a guest-scoped MCP connection.

```powershell
$env:HOSTEL_GUEST_ID = "guest-1001"
$env:HOSTEL_APPROVAL_SECRET = "replace-with-a-random-secret-of-at-least-32-chars"
uv run python -m app.mcp_server.server
```

The server communicates over stdio. Configure an MCP client to launch this
command from this project directory.

## MCP tools

| Tool | Intended caller | Effect |
|---|---|---|
| `get_my_booking` | Agent | Read only authenticated guest's booking |
| `get_hostel_information` | Agent | Read public hostel information |
| `request_checkout_change` | Agent | Create a pending request; no booking mutation |
| `approve_checkout_change` | Trusted application only | Apply a change with a signed approval grant |

**Important:** Do not expose `approve_checkout_change` to the LLM's tool list.
The application issues a short-lived HMAC grant only after explicit guest
approval. The MCP tool validates the grant against the guest, pending request,
booking, and exact requested checkout date.

See [MCP tool security and local setup](docs/mcp-tools.md) and
[architecture decisions](docs/architecture.md).

## LangGraph agent

The LangGraph ReAct agent is connected to the MCP server through
`langchain-mcp-adapters`. The LLM receives only these tools:

- `get_my_booking`
- `get_hostel_information`
- `request_checkout_change`

The approval-only MCP tool is not in the LLM tool list. The checkout tool
creates a pending request and uses LangGraph `interrupt()` to pause the
conversation. On explicit approval, trusted graph code creates a short-lived
signed grant and invokes the approval-only MCP tool.

### Configure and run a conversation

Set `OPENAI_API_KEY`, `HOSTEL_APPROVAL_SECRET`, and the model name in `.env`.
The guest ID passed to the runner must come from authenticated application
context; this local example uses the mock guest ID for development only.

## FastAPI application

The authenticated HTTP layer is now available. Configure `HOSTEL_DEMO_TOKENS`
as a JSON map of random bearer tokens to mock guest IDs, then run:

```powershell
$env:HOSTEL_DEMO_TOKENS = '{"paste-a-long-random-token-here":"guest-1001"}'
uv run uvicorn app.api.main:app --reload
```

The API exposes `POST /api/chat`, `GET /api/conversations/{session_id}`, and
`POST /api/approvals/{session_id}`. Guest identity is resolved from the
server-side bearer-token map; the client cannot set `guest_id`. The token map
is a demo authentication adapter only. See [FastAPI API guide](docs/api.md)
for request examples and production-authentication notes.

```python
import asyncio
from app.agent.runtime import run_conversation

async def main():
    result = await run_conversation(
        guest_id="guest-1001",
        session_id="demo-session-001",
        message="Can you tell me my booking details?",
    )
    print(result)

asyncio.run(main())
```

When a checkout change is requested, LangGraph returns an interrupt payload.
Display the exact current and requested dates to the guest. After the guest
chooses, resume the same thread:

```python
result = await run_conversation(
    guest_id="guest-1001",
    session_id="demo-session-001",
    message="",
    approval={"approved": True},
)
```

Use `{"approved": False}` to reject. The same `session_id` is required to
resume the saved graph state. The approval decision must come from an explicit
guest interaction, never from the model.

The runner uses SQLite checkpointing at `CHECKPOINT_DB` and enforces
`MAX_AGENT_STEPS` as the LangGraph recursion limit. The FastAPI layer stores conversation ownership and transcript metadata in
SQLite; LangGraph checkpoints retain the actual agent state.

## Tests

```powershell
uv run pytest -v
uv run ruff check app tests
```

## Assignment scope and security

- Guest identity comes from trusted application context, never a user prompt.
- Every read and write is scoped to that guest.
- Checkout requests are pending until explicitly approved.
- Approval is checked server-side; a LangGraph interrupt alone is not authorization.
- The agent has a bounded execution limit.
- Unrelated requests are declined.
- Mock data only; no real hostel integrations.

## Implementation status

- [x] Foundation, mock data, Pydantic models, JSON loader
- [x] Guest-scoped hostel service and MCP server tools
- [x] Pending checkout request and signed approval grant validation
- [ ] LangGraph MCP client and agent graph
- [x] FastAPI bearer authentication, guest/session context, chat and approval API
- [ ] End-to-end scenario tests and demo
