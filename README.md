# SignalDesk

SignalDesk is a telecom support triage demo that shows a visible, programmatic Codex workflow inside a product. Each incoming ticket launches a Python agentic workflow that:

- correlates the incident against active outages
- checks area-level network performance in parallel
- estimates customer impact and blast radius
- selects a disposition
- asks a Codex-focused agent to generate a durable operational artifact
- persists escalations and outbound notifications as first-class system actions

The UI makes the workflow obvious: the run timeline, workflow graph, geospatial evidence, downstream operational actions, and generated artifact update live on the incident page.

## Stack

- FastAPI backend
- Python agent workflow using the OpenAI Agents SDK format
- SQLite persistence
- Session-based login
- Static frontend with a custom operations-console UI

## Demo Login

- Email: `demo@signaldesk.ai`
- Password: `demo123`

## Setup

1. Create a virtual environment.
2. Install dependencies:

```bash
uv sync --extra dev
```

3. Start the app:

```bash
uv run uvicorn app.main:app --reload
```

4. Open [http://127.0.0.1:8000](http://127.0.0.1:8000)

## OpenAI mode

By default the app runs in `DEMO_MODE=true`, which uses deterministic local tools and simulated agent latency so the workflow is reproducible.

To switch to live OpenAI-backed execution:

```bash
export OPENAI_API_KEY=sk-...
export DEMO_MODE=false
```

The app will then use:

- `gpt-5.5` for reasoning-oriented agent steps
- `gpt-5.3-codex` for the durable ops artifact step

## Tests

```bash
uv run pytest
```

## Full end-to-end smoke test

This runs the real FastAPI server on a temporary database, logs in over HTTP, submits three live incident scenarios, waits for each async workflow to finish, and verifies the outcomes:

```bash
uv run python scripts/e2e_smoke.py
```

## Telecom MCP server

The telecom tool layer is also exposed as a local MCP server so the same enterprise-style tools can be consumed outside the web app:

```bash
uv run signaldesk-telecom-mcp
```

It exposes tools for:

- active issue lookup
- area network snapshot
- telemetry history
- change-window correlation

## Product framing

This is intentionally a vertical slice rather than a full enterprise integration. The interfaces are shaped so the next step is replacing the mock active-issue lookup and network telemetry functions with real internal services or a remote MCP server.
