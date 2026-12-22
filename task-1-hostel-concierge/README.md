# Task 1 — Sunrise Hostel Concierge

A single AI concierge agent for a fictional hostel. The application demonstrates an agent tool-calling loop, MCP-hosted tools, application-provided guest context, human approval for a consequential action, and bounded execution.

## Technology

- Python 3.12
- FastAPI
- LangGraph
- LangChain OpenAI integration
- MCP Python SDK
- Pydantic
- JSON mock data
- SQLite LangGraph checkpointer
- Pytest and Ruff

## Architecture

```text
Authenticated Guest / Chat UI
          |
          v
      FastAPI API
          |  Injects trusted guest_id and session_id
          v
    LangGraph Concierge
          |  MCP client
          v
     MCP Tool Server
       |        |
       v        v
  Read tools  Checkout change tools
       |        |
       +----+---+
            v
      JSON mock data

LangGraph state/checkpointing stores conversation progress. A human approval gate
pauses a pending checkout change; the action service independently validates the
approval before applying the update.
```

## Assignment scope

- Answer questions about the authenticated guest's booking and hostel information.
- Prevent access to another guest's booking.
- Request checkout changes without applying them immediately.
- Pause for explicit human approval before applying a checkout change.
- Keep a bounded agent execution loop.
- Decline unrelated requests.
- Use mock data only; no real hostel integrations.

## Project layout

```text
task-1-hostel-concierge/
├── app/
│   ├── api/
│   ├── agent/
│   ├── core/
│   ├── mcp_server/
│   ├── models/
│   └── services/
├── data/
├── docs/
├── tests/
├── .env.example
├── pyproject.toml
└── README.md
```

## Setup

Install Python 3.12 and uv, then:

```powershell
cd task-1-hostel-concierge
uv sync --all-groups
Copy-Item .env.example .env
```

Add an LLM API key to `.env` before starting the agent. Never commit real secrets.

## Run

The implementation is being developed milestone by milestone. Start with data/model tests:

```powershell
uv run pytest -v
uv run ruff check app tests
```

## Security notes

- Guest identity must come from a trusted authenticated application context, never from a user prompt or model-generated tool argument.
- MCP tools must enforce guest ownership on every read and write.
- A pending approval must be bound to the guest, booking, requested checkout date, and pending change ID.
- The approval endpoint must validate the pending change server-side. A LangGraph interrupt is a workflow pause, not an authorization control.
- Do not expose raw JSON records or other guests' personal data to the model.

## Status

Foundation and mock-data milestone. Subsequent milestones add the MCP server, LangGraph graph, approval/resume flow, API endpoints, and scenario tests.
