# Task 1 — Sunrise Hostel Concierge

A single AI concierge agent for a fictional hostel. It demonstrates an LLM
tool-calling loop, MCP-hosted tools, authenticated guest context, human approval
for consequential booking actions, conversation history and bounded execution.

## Technology

- Python 3.12, FastAPI, LangGraph, LangChain Google GenAI integration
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

Check-in / checkout action:
  agent -> create pending action -> LangGraph interrupt
  -> guest approves/rejects -> graph resumes same checkpoint
  -> trusted code issues HMAC grant -> application-only approval branch of the same MCP action tool
  -> service validates guest + booking + action + exact timestamp
```

The model never receives a guest ID, room selector, approval token, or the
application-only approval branch. The API derives identity from its bearer-token map and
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
├── console.py       # Interactive terminal chat client
├── .env.example
└── pyproject.toml
```

## Setup

Install Python 3.12 and [uv](https://docs.astral.sh/uv/), then:

```powershell
cd task-1-hostel-concierge
uv sync --all-groups
Copy-Item .env.example .env
```

Edit `.env`:

- Set `GOOGLE_API_KEY` with your Gemini API key from Google AI Studio.
- Set `HOSTEL_APPROVAL_SECRET` to a random secret of at least 32 characters.
- Set `HOSTEL_DEMO_TOKENS` to a JSON object mapping an opaque random bearer
  token to a mock guest ID, e.g. `{"my-long-random-token":"guest-1001"}`.
- `MAX_AGENT_STEPS` defaults to 8.
- `CHECKPOINT_DB` and `API_SESSION_DB` are local SQLite paths.

Never commit `.env`, API keys, bearer tokens or approval secrets.

## Run the API

```powershell
uv run uvicorn app.api.main:app --reload
```

Open `http://127.0.0.1:8000/docs`. Use the bearer token configured for
`guest-1001` (Rahul, room 305) with the Authorize control.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Liveness |
| POST | `/api/chat` | Start or continue a conversation |
| GET | `/api/conversations/{session_id}` | Read the guest's own conversation |
| POST | `/api/approvals/{session_id}` | Approve or reject a pending booking action |

See [FastAPI API guide](docs/api.md) for request examples.

## Run the interactive console

The console is a thin HTTP client of the same FastAPI application. It does not
create a second agent or connect to MCP directly. It sends the bearer token to
FastAPI, keeps the returned `session_id` for the lifetime of the chat, and
prompts for an explicit yes/no decision whenever the API returns a pending
approval interrupt.

Start the API in the first terminal:

```powershell
uv run uvicorn app.api.main:app --reload
```

Start the console from the project directory in a second terminal:

```powershell
uv run python console.py
```

Enter the bearer token configured in `HOSTEL_DEMO_TOKENS` when prompted.
Alternatively, set `HOSTEL_CONSOLE_TOKEN` in your local `.env` to avoid
entering it each time. The optional `HOSTEL_API_URL` setting defaults to
`http://127.0.0.1:8000`.

The console reuses one conversation session until the user exits. On a
booking-action interrupt, it displays the action details, asks for approval,
and calls the approval endpoint to resume that same LangGraph checkpoint.
Swagger remains available for inspecting and testing the underlying API.

## MCP tools and approval boundary

The MCP server exposes exactly two tools:

| Tool | Purpose |
|---|---|
| `get_my_booking` | Read the authenticated guest's booking and public hostel information |
| `request_booking_action` | Request check-in or checkout; no mutation before approval |

The action tool accepts `check_in` or `check_out`. Checkout requires an exact
ISO 8601 timestamp, including time and timezone. The same MCP action tool has
an application-only approval branch requiring a signed HMAC grant. The
LLM-facing wrapper rejects model-supplied approval credentials. After explicit
guest approval, trusted graph code invokes the application-only branch. The
service validates the signature, guest, pending request, booking, action,
timestamp and unchanged booking state before mutation.

See [MCP trust boundaries](docs/mcp-tools.md), [architecture decisions](docs/architecture.md),
and the [half-page design note](docs/design-note.md).

## Mock scenarios

The JSON file contains six fictional guests, including confirmed, checked-in,
checked-out and not-yet-arrived bookings. Required evaluation scenarios:

- **R1:** guest asks for their own room and checkout details.
- **R2:** guest requests checkout at 7:00 AM; the exact timestamp is not applied
  until explicit approval.
- **R3:** guest in room 305 asks for room 204 details; access is denied.
- **R4:** guest asks for weather; the concierge declines the unrelated request.
- **Extra:** check-in approval, invalid action/timestamp, approval rejection,
  cross-guest session isolation, tool-failure handling and configured step limit.

## Run tests and lint

```powershell
uv run pytest -v
uv run ruff check app tests console.py
```

GitHub Actions runs the test and lint checks on pushes and pull requests.

## Demo and evidence

Follow the timed [2–3 minute demo script](docs/demo-script.md). Expected
request/tool sequences are in [scenario traces](docs/scenario-traces.md).
Capture actual screenshots during the live run and save them under
`docs/evidence/`; see the [evidence checklist](docs/evidence/README.md). Do not
represent expected traces as captured screenshots.

## Assignment completion checklist

- [x] Single LangGraph concierge agent with MCP tool-calling loop
- [x] Mock JSON data with six guests and varied booking lifecycle states
- [x] Trusted authenticated guest context; no user/model-selected identity
- [x] Guest-scoped booking lookup and public hostel information
- [x] Check-in and checkout actions pause for human approval before mutation
- [x] Checkout supports exact date/time; approval grant binds the timestamp
- [x] Application-only approval branch protected by a signed, short-lived grant
- [x] Conversation history, SQLite checkpointing and session ownership
- [x] Configurable step limit with a user-facing stop response
- [x] Invalid actions, timestamps and ineligible booking states rejected
- [x] Cross-room/cross-guest isolation and unrelated-request policy
- [x] API, service and scenario tests plus CI workflow
- [x] Architecture note, API/MCP documentation, scenario traces and timed demo guide
- [ ] Record live screenshots and attach them under `docs/evidence/`

## Demo-only limitations

The bearer-token map and JSON file are assignment adapters, not production
identity or persistence systems. Production deployment would replace them with
verified OIDC/JWT authentication, durable transactional storage, audit logging
and operational secret management.
