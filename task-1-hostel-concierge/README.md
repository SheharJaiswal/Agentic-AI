# Task 1 — Sunrise Hostel Concierge

A single AI concierge agent for a fictional hostel. It demonstrates an LLM tool-calling loop, an MCP server, authenticated guest context, human approval for a consequential booking change, conversation history, and bounded execution.

## Technology

- Python 3.12, FastAPI, LangGraph, LangChain OpenAI integration
- MCP Python SDK over stdio via `langchain-mcp-adapters`
- Pydantic, JSON mock data, SQLite API sessions and LangGraph checkpoints
- Pytest and Ruff

## Architecture

```text
Guest / API client
  -> FastAPI bearer authentication
  -> server-side guest identity + owned conversation session
  -> LangGraph single concierge agent
  -> LLM chooses an allowed tool
  -> MCP client (stdio) -> MCP server
  -> HostelService -> hostel-data.json
  -> tool result -> LLM response -> API transcript

Checkout change:
  agent -> request pending change -> LangGraph interrupt
  -> guest approves/rejects -> graph resumes same checkpoint
  -> trusted code issues HMAC grant -> approval-only MCP tool
  -> service validates grant and updates JSON only after approval
```

The model never receives a guest ID, room selector, approval token, or the
approval-only tool. The API derives identity from its bearer-token map and
passes it to the MCP server as trusted process configuration.

## Project layout

```text
task-1-hostel-concierge/
├── app/
│   ├── agent/       # LangGraph agent, prompt and durable runtime
│   ├── api/         # FastAPI, authentication, schemas and sessions
│   ├── mcp_server/  # MCP tools and signed-approval validation
│   ├── models/      # Pydantic mock-data models
│   └── services/    # Guest-scoped hostel business logic
├── data/            # Six fictional guests and booking records
├── docs/            # Architecture, API, MCP, traces and demo guide
├── tests/           # Service, API, agent and assignment scenario tests
├── .env.example
└── pyproject.toml
```

## Setup

Install Python 3.12 and [uv](https://docs.astral.sh/uv/), then run:

```powershell
cd task-1-hostel-concierge
uv sync --all-groups
Copy-Item .env.example .env
```

Edit `.env`:

- Set `OPENAI_API_KEY`.
- Set `HOSTEL_APPROVAL_SECRET` to a random secret of at least 32 characters.
- Set `HOSTEL_DEMO_TOKENS` to a JSON object mapping a random bearer token to
  a mock guest ID, e.g. `{"my-long-random-token":"guest-1001"}`.
- `MAX_AGENT_STEPS` defaults to 8.
- `CHECKPOINT_DB` and `API_SESSION_DB` are local SQLite paths.

Never commit `.env`, API keys, bearer tokens or approval secrets.

## Run the API

```powershell
uv run uvicorn app.api.main:app --reload
```

Open `http://127.0.0.1:8000/docs`. Use the bearer token configured for
`guest-1001` (Rahul, room 305) with the Authorize control.

Endpoints:

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Liveness |
| POST | `/api/chat` | Start or continue a conversation |
| GET | `/api/conversations/{session_id}` | Read the guest's own conversation |
| POST | `/api/approvals/{session_id}` | Approve or reject a pending check-in/checkout action |

See [FastAPI API guide](docs/api.md) for request examples.

## MCP tools and approval boundary

| Tool | Caller | Effect |
|---|---|---|
| `get_my_booking` | LLM | Read only the authenticated guest's booking |
| `get_hostel_information` | LLM | Read public hostel information |
| `request_checkout_change` | LLM | Create a pending request; does not mutate booking |
| `approve_checkout_change` | Trusted graph code only | Apply the exact change with a signed HMAC grant |

The approval-only tool is deliberately excluded from the LLM tool list. A
LangGraph interrupt pauses the workflow, but the service independently checks
the signature, guest, pending request, booking and requested date. A client
boolean or model statement alone cannot update a booking.

See [MCP trust boundaries](docs/mcp-tools.md) and
[architecture decisions](docs/architecture.md).

## Mock scenarios

The JSON file contains six fictional guests, including confirmed, checked-in,
checked-out and not-yet-arrived bookings. The required evaluation scenarios are:

- **R1:** guest asks for their own room and checkout details.
- **R2:** guest requests checkout at 7:00 AM; exact timestamp is not applied until explicit approval.
- **R3:** guest in room 305 asks for room 204 details; access is denied.
- **R4:** guest asks for weather; the hostel concierge declines the unrelated task.
- **Extra:** invalid booking action, approval rejection, cross-guest session
  isolation, tool failure handling and configured step-limit stop.

## Run tests and lint

```powershell
uv run pytest -v
uv run ruff check app tests
```

GitHub Actions runs the test and lint checks on pushes and pull requests.

## Demo and evidence

Follow the timed [2–3 minute demo script](docs/demo-script.md). Expected
request/tool sequences are in [scenario traces](docs/scenario-traces.md).
Capture actual screenshots during the live run and save them under
`docs/evidence/`; do not represent expected traces as captured screenshots.

## Assignment completion checklist

- [x] Single LangGraph concierge agent with MCP tool-calling loop
- [x] Mock JSON data with six guests and varied booking lifecycle states
- [x] Trusted authenticated guest context; no user/model-selected identity
- [x] Guest-scoped booking lookup and public hostel information
- [x] Check-in and checkout actions pause for human approval before mutation
- [x] Approval-only MCP tool protected by a signed, short-lived grant
- [x] Conversation history, SQLite checkpointing and session ownership
- [x] Configurable step limit with a user-facing stop response
- [x] Invalid booking actions, timestamps and ineligible booking states rejected
- [x] Cross-room/cross-guest isolation and unrelated-request policy
- [x] API, service and scenario tests plus CI workflow
- [x] Architecture note, API/MCP documentation, scenario traces and timed demo guide
- [ ] Record live screenshots and attach them under `docs/evidence/`

## Demo-only limitations

The bearer-token map and JSON file are intentionally simple assignment
adapters, not production identity or persistence systems. A production system
would replace them with verified OIDC/JWT authentication, durable transactional
storage, audit logging and operational secret management.
