# TaskManager: Django + React + Claude

[![CI](https://github.com/efealco/taskmanager/actions/workflows/ci.yml/badge.svg)](https://github.com/efealco/taskmanager/actions/workflows/ci.yml)

A task management app with a Django REST API, a React + TypeScript client, and Claude-powered features: AI task breakdown, a streaming project summary, an agentic triage loop with human approval, and an MCP server so Claude Desktop or Claude Code can read and create tasks.

## Tech Stack

| Layer | Technology |
|---|---|
| Backend API | Django 5.2 LTS, Django REST Framework, drf-spectacular (OpenAPI) |
| Auth | JWT (`djangorestframework-simplejwt`); per-user API tokens for the MCP server |
| Async | Celery + Redis (triage runs, email notifications) |
| AI | Official `anthropic` Python SDK, Pydantic structured outputs, `mcp` Python SDK (FastMCP-style server) |
| Database | PostgreSQL in Docker, SQLite for local development |
| Frontend | React 19, TypeScript (strict), Vite 8, TanStack Query, React Router 7, Vitest + Testing Library |
| Tooling | uv, ruff, mypy (AI layer), pip-audit, ESLint (typescript-eslint), npm audit |
| Containers | Docker Compose (db, redis, backend, worker, frontend) |
| CI | GitHub Actions: backend (ruff, mypy, migrations, OpenAPI, pytest with coverage gate, evals, pip-audit); frontend (lint, typecheck, tests, build, audit) |

---

## Architecture

```mermaid
flowchart LR
    subgraph Browser
        SPA["React SPA<br/>(TanStack Query, EventSource)"]
    end
    subgraph Clients
        Desktop["Claude Desktop / Claude Code"]
    end
    subgraph Backend
        API["DRF API<br/>/api/tasks, /api/tasks/projects/:id/ai"]
        SVC["apps/ai services.py<br/>single Claude client, logging, errors"]
        DB[("PostgreSQL<br/>tasks, AI logs, triage runs")]
        Worker["Celery worker<br/>triage loop"]
        MCP["mcp_server.py<br/>stdio MCP tools"]
    end
    Redis[(Redis)]
    Claude["Claude API"]

    SPA -- "JWT, JSON" --> API
    SPA -- "SSE via one-time ticket" --> API
    API --> SVC
    API --> DB
    API -- "enqueue run" --> Redis
    Redis --> Worker
    Worker --> SVC
    Worker --> DB
    SVC -- "messages.parse / create / stream" --> Claude
    Desktop -- "MCP over stdio, API token" --> MCP
    MCP --> DB
```

### Layout

```
backend/
  config/            settings, URLs, ASGI/WSGI, Celery app, API exception handler
  apps/accounts/     custom User, UserProfile, ApiToken (hashed), create_api_token command
  apps/tasks/        projects, tasks, comments, email notifications
  apps/ai/           AI layer: services, breakdown, summary (SSE), triage (tool loop), admin usage stats
  mcp_server.py      MCP server exposing projects and tasks
  evals/             breakdown cases, recorded fixtures, grader, live runner
  tests/             pytest suite (fakes for the Claude client; no network)
frontend/
  src/api/           typed Axios client, AI endpoints, domain types
  src/hooks/         React Query hooks (tasks, AI), auth context
  src/components/    breakdown dialog, summary panel (EventSource), triage panel, route guard
  src/lib/           pure helpers (draft selection, summary reducer) with unit tests
```

---

## AI Features

| Feature | Where | How it works |
|---|---|---|
| Task breakdown | `POST /api/tasks/projects/{id}/ai/breakdown/`, then `.../breakdown/apply/` | Claude returns 3 to 10 tasks through a Pydantic schema (structured output). The user reviews and edits the preview. Apply creates the tasks in one transaction. |
| Status summary | `POST .../ai/summary/ticket/` then `GET .../ai/summary/stream/?ticket=` | Server-Sent Events. The browser's `EventSource` cannot send an `Authorization` header, so it first exchanges its JWT for a 60-second, project-bound ticket. |
| Triage | `POST .../ai/triage/` (Celery), `GET .../ai/triage/{run}/`, `.../ai/suggestions/{id}/approve/` or `reject/` | A manual tool loop with a hard iteration cap (`AI_TRIAGE_MAX_ITERATIONS`). Read tools are scoped to the project; `propose_update` only records a suggestion. Nothing changes until a human approves it. |
| MCP server | `backend/mcp_server.py` | Tools `list_projects`, `list_tasks`, `create_task`. Each call runs as the owner of a per-user API token. |
| AI status | `GET /api/ai/status/` | Tells the SPA whether AI is configured. The SPA hides AI controls when it is not. |

All AI endpoints return `503` with `code: ai_unavailable` when `ANTHROPIC_API_KEY` is unset. Refusals map to `422 ai_refusal`, truncation to `422 ai_truncated`, rate limits to `429`, and upstream failures to `502` or `503`.

### Design decisions

- **Server-side key only.** `ANTHROPIC_API_KEY` is read by Django from the environment. The browser never sees it, and `/api/ai/status/` returns only a boolean and the model name.
- **One service layer.** Every call goes through `apps/ai/services.py`. It owns the model (`ANTHROPIC_MODEL`, default `claude-opus-5-5`), the explicit `output_config.effort`, SDK retries, typed error mapping, and an `AIRequestLog` row per call with input, output, and cache tokens, latency, and outcome.
- **Structured outputs for data.** Breakdown uses `client.messages.parse(output_format=TaskBreakdown)`. Triage tool inputs are validated with Pydantic on the server, and the model's arguments are never trusted raw.
- **Human approval for writes.** The triage agent cannot modify tasks. It records `TriageSuggestion` rows, and a human approves each one.
- **Prompt-injection hygiene.** User-written text (goals, titles, descriptions) is wrapped in XML-style tags and labelled as data in system prompts. Dependency indexes and tool scopes are checked server-side.
- **Membership is enforced everywhere.** Creating a task now requires project membership, the same rule the AI endpoints use.
- **Observability.** The Django admin at `/admin/ai/airequestlog/` shows call counts, token totals, and errors per feature.
- **Streaming in production.** The dev server and WSGI both stream. For production, run ASGI so streams do not hold a sync worker: `uvicorn config.asgi:application --workers 2`. Nginx should set `X-Accel-Buffering: no`, which the view already sends.

### Evals

`backend/evals/breakdown_cases.jsonl` holds 12 goals, each with a task-count range, keywords the output must mention, and an effort budget. `evals/grader.py` checks schema validity, count range, keyword coverage, dependency validity and acyclicity, and the budget.

```bash
cd backend
uv run python evals/run_eval.py                  # offline, against evals/fixtures/breakdown_recorded.json (also run in pytest)
uv run python evals/run_eval.py --live --record  # calls Claude (needs ANTHROPIC_API_KEY and a migrated DB) and re-records the fixtures
```

The checked-in fixtures are hand-written representative outputs, so CI is deterministic. Re-record them with `--live --record` before relying on the grades for a model change.

---

## MCP Server Setup

Issue a token for your user (the raw value is printed once):

```bash
cd backend
uv run python manage.py create_api_token you@example.com --name laptop
```

**Claude Code:**

```bash
claude mcp add taskmanager \
  -e TASKMANAGER_API_TOKEN=tm_your_token \
  -- uv run --project /absolute/path/to/taskmanager/backend python /absolute/path/to/taskmanager/backend/mcp_server.py
```

**Claude Desktop** (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "taskmanager": {
      "command": "uv",
      "args": ["run", "--project", "/absolute/path/to/taskmanager/backend", "python", "/absolute/path/to/taskmanager/backend/mcp_server.py"],
      "env": { "TASKMANAGER_API_TOKEN": "tm_your_token" }
    }
  }
}
```

The server uses `DATABASE_URL` from `backend/.env`, so run it against the same database as the API. Tokens are stored as SHA-256 digests and can be revoked by deleting the `ApiToken` row in the admin.

---

## Quick Start (Docker, recommended)

```bash
# 1. Clone and create the backend env file
git clone https://github.com/efealco/taskmanager.git
cd taskmanager
cp backend/.env.example backend/.env

# 2. Optional: enable AI features (the key stays on the server)
export ANTHROPIC_API_KEY=sk-ant-...

# 3. Start everything
docker compose up --build

# 4. Optional: create an admin user
docker compose exec backend python manage.py createsuperuser
```

- React app: http://localhost:5173
- API base: http://localhost:8000/api/
- OpenAPI docs (Swagger UI): http://localhost:8000/api/docs/ (raw schema at `/api/schema/`)
- Django admin, including AI usage stats: http://localhost:8000/admin/

---

## Local Development

Requires [uv](https://docs.astral.sh/uv/), Python 3.12, Node 22, and Redis for Celery.

### Backend

```bash
cd backend
uv sync                              # creates .venv from uv.lock (dev group included by default)
cp .env.example .env                 # then set DATABASE_URL=sqlite:///db.sqlite3 and REDIS_URL=redis://localhost:6379/0
uv run python manage.py migrate
uv run python manage.py runserver
uv run celery -A config worker --loglevel=info    # in another terminal, needs Redis
```

### Frontend

```bash
cd frontend
npm ci
npm run dev        # Vite proxies /api to http://localhost:8000 (override with API_PROXY_TARGET)
```

### Quality gates (what CI runs)

```bash
# backend
cd backend
uv run ruff check . && uv run ruff format --check .
uv run mypy apps/ai mcp_server.py
uv run python manage.py makemigrations --check --dry-run
uv run python manage.py spectacular --validate --fail-on-warn --file openapi.yml
uv run pytest                        # 80% coverage gate in pytest.ini
uv run python evals/run_eval.py

# frontend
cd frontend
npm run lint && npm run typecheck && npm test && npm run build && npm audit
```

---

## API Reference

All list endpoints are paginated (20 items per page, `?page=`). Errors include `detail` and, for AI and auth errors, a machine-readable `code`. The full schema is at `/api/schema/`, with Swagger UI at `/api/docs/`.

### Authentication

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/auth/token/` | Obtain JWT tokens (`email` + `password`) |
| `POST` | `/api/auth/token/refresh/` | Refresh access token |
| `POST` | `/api/accounts/register/` | Register (`email`, `username`, `password`, `password_confirm`) |
| `GET/PATCH` | `/api/accounts/me/` | Get or update current user |

### Projects and tasks

| Method | Endpoint | Description |
|---|---|---|
| `GET/POST` | `/api/tasks/projects/` | List or create projects |
| `GET/PATCH/DELETE` | `/api/tasks/projects/<id>/` | Retrieve / update / delete |
| `GET` | `/api/tasks/projects/<id>/stats/` | Task status breakdown |
| `GET` | `/api/tasks/` | List tasks (`?project=`, `?status=`, `?priority=`, `?assignee=me`, `?search=`) |
| `POST` | `/api/tasks/` | Create task (project membership required) |
| `GET/PATCH/DELETE` | `/api/tasks/<id>/` | Retrieve / update / delete |
| `GET/POST` | `/api/tasks/<id>/comments/` | List or add comments |

### AI

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/ai/status/` | `{enabled, model}` |
| `POST` | `/api/tasks/projects/<id>/ai/breakdown/` | Goal to task preview (`{goal}`) |
| `POST` | `/api/tasks/projects/<id>/ai/breakdown/apply/` | Create the reviewed tasks (`{tasks}`) |
| `POST` | `/api/tasks/projects/<id>/ai/summary/ticket/` | Short-lived ticket for the summary stream |
| `GET` | `/api/tasks/projects/<id>/ai/summary/stream/?ticket=` | SSE: `delta`, `done`, `error` events |
| `GET/POST` | `/api/tasks/projects/<id>/ai/triage/` | List runs, or start one (202, runs in Celery) |
| `GET` | `/api/tasks/projects/<id>/ai/triage/<run>/` | Run status, summary, suggestions |
| `GET` | `/api/tasks/projects/<id>/ai/suggestions/?decision=pending` | Suggestions (`pending`, `approved`, `rejected`, or `all`) |
| `POST` | `/api/tasks/projects/<id>/ai/suggestions/<sid>/approve/` | Apply the suggested change |
| `POST` | `/api/tasks/projects/<id>/ai/suggestions/<sid>/reject/` | Reject it |

---

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `SECRET_KEY` | *(required)* | Django secret key |
| `DEBUG` | `False` | Debug mode (`.env.example` sets `True` for local development) |
| `ALLOWED_HOSTS` | `*` | Comma-separated hostnames |
| `DATABASE_URL` | `sqlite:///db.sqlite3` | Database connection string |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis / Celery broker |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:5173` | Allowed CORS origins |
| `ANTHROPIC_API_KEY` | *(empty)* | Enables AI features. Empty means AI endpoints return 503 and the UI hides AI controls. Server-side only. |
| `ANTHROPIC_MODEL` | `claude-opus-5-5` | Model for all AI features |
| `ANTHROPIC_EFFORT` | `medium` | `output_config.effort` (`low`, `medium`, `high`, `xhigh`, `max`) |
| `ANTHROPIC_TIMEOUT_SECONDS` | `120` | SDK request timeout |
| `ANTHROPIC_MAX_RETRIES` | `2` | SDK retry count for transient errors |
| `AI_TRIAGE_MAX_ITERATIONS` | `6` | Hard cap on triage tool-loop turns |
| `AI_STREAM_TICKET_MAX_AGE` | `60` | Seconds a summary-stream ticket stays valid |
| `TASKMANAGER_API_TOKEN` | *(none)* | Used by `mcp_server.py` only |
| `API_PROXY_TARGET` | `http://localhost:8000` | Frontend dev server: backend URL that `/api` is proxied to |

---

## Upgrade Notes

- The GitLab pipeline (`.gitlab-ci.yml`) was removed. It referenced `requirements.txt`, which is replaced by `pyproject.toml` and `uv.lock`, and GitHub Actions is the CI of record. Container build and push are not wired up yet.
- `flake8` is replaced by `ruff` (lint and format). `django-filter` was an unused dependency and was removed.
- Frontend migrated from JavaScript to TypeScript (strict) with React 19 and Vite 8.
