# TaskManager — Full-Stack Django + React Application

[![CI](https://github.com/efealco/taskmanager/actions/workflows/ci.yml/badge.svg)](https://github.com/efealco/taskmanager/actions/workflows/ci.yml)

A task management app: a Django REST API with JWT authentication and Celery-based email notifications, and a React single-page client.

## Tech Stack

| Layer | Technology |
|---|---|
| Backend API | Django 5.2 LTS, Django REST Framework |
| Auth | JWT via `djangorestframework-simplejwt` |
| Async tasks | Celery + Redis |
| Database | PostgreSQL (SQLite for local dev) |
| Frontend | React 18, Vite, React Query, Axios, React Router 7 |
| Containerisation | Docker + Docker Compose |
| CI | GitHub Actions (backend: lint, migrations, tests; frontend: lint, build) |
| Testing | pytest, pytest-django, factory-boy |

---

## Architecture Overview

```
taskmanager/
├── backend/
│   ├── config/             # Django settings, URLs, Celery app
│   ├── apps/
│   │   ├── accounts/       # Custom User model, UserProfile, JWT auth
│   │   └── tasks/          # Projects, Tasks, Comments, Celery tasks
│   └── tests/              # pytest test suite with factory-boy
├── frontend/
│   └── src/
│       ├── api/            # Axios client with JWT interceptors
│       ├── components/     # Shared UI (route guard)
│       ├── hooks/          # React Query hooks + Auth context
│       └── pages/          # Dashboard, Project board, Task detail
├── .github/workflows/ci.yml  # GitHub Actions CI
├── .gitlab-ci.yml            # Original GitLab pipeline (not run by GitHub)
└── docker-compose.yml
```

### Key Design Decisions

- **Custom User model** (`accounts.User`) — extends `AbstractUser` with `email` as the primary login field. Always do this at the start of a project before any migrations.
- **Django signals** — `post_save` on `User` auto-creates a `UserProfile`; `pre_save`/`post_save` on `Task` detects assignee changes and fires a Celery notification, avoiding duplicate emails.
- **Celery async tasks** — email notifications run in a worker process so HTTP responses are never blocked by I/O. Uses `bind=True` + `max_retries` for resilient retry logic.
- **Custom DRF permissions** — `IsProjectMemberOrOwner`, `IsTaskProjectMember`, and `IsCommentAuthorOrReadOnly` enforce object-level access control.
- **React Query** — all server state lives in the query cache; mutations auto-invalidate relevant queries for optimistic-feeling UX without manual state management.
- **JWT interceptor** — Axios response interceptor transparently refreshes tokens on 401 and retries the original request.

---

## Quick Start (Docker — recommended)

### Prerequisites
- Docker Desktop ≥ 4.x

```bash
# 1. Clone the repo
git clone https://github.com/efealco/taskmanager.git
cd taskmanager

# 2. Create the backend env file (the compose file reads it; the defaults are for local use only)
cp backend/.env.example backend/.env

# 3. Start all services
docker compose up --build

# 4. In a separate terminal, create a superuser (optional)
docker compose exec backend python manage.py createsuperuser
```

- **API base**: http://localhost:8000/api/ (see [API Reference](#api-reference))
- **React app**: http://localhost:5173
- **Django admin**: http://localhost:8000/admin/

---

## Local Development (without Docker)

Requires Python 3.12 (the version used by CI and the backend Dockerfile), Node 22 (the version used by CI), and Redis for Celery.

### Backend

```bash
cd backend

# Create and activate a virtual environment
python3.12 -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
```

`.env.example` points the database and Redis at the Docker Compose service names. For local runs, edit `backend/.env` and set:

```
DATABASE_URL=sqlite:///db.sqlite3
REDIS_URL=redis://localhost:6379/0
```

Optionally replace `SECRET_KEY` with a long random string. Then:

```bash
# Run migrations
python manage.py migrate

# Start the dev server
python manage.py runserver
```

Start a Celery worker (requires Redis running locally, e.g. `redis-server`):
```bash
celery -A config worker --loglevel=info
```

### Frontend

```bash
cd frontend
npm ci
npm run dev
```

The Vite dev server proxies `/api` to `http://localhost:8000`. Set `API_PROXY_TARGET` to use a different backend URL.

---

## API Reference

All list endpoints are paginated (20 items per page, `?page=`).

### Authentication

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/auth/token/` | Obtain JWT tokens (`email` + `password`) |
| `POST` | `/api/auth/token/refresh/` | Refresh access token |
| `POST` | `/api/accounts/register/` | Register new user (`email`, `username`, `password`, `password_confirm`) |
| `GET/PATCH` | `/api/accounts/me/` | Get or update current user |

### Projects

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/tasks/projects/` | List user's projects |
| `POST` | `/api/tasks/projects/` | Create project |
| `GET/PATCH/DELETE` | `/api/tasks/projects/<id>/` | Retrieve / update / delete |
| `GET` | `/api/tasks/projects/<id>/stats/` | Task status breakdown |

### Tasks

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/tasks/` | List tasks (supports `?project=`, `?status=`, `?priority=`, `?assignee=me`, `?search=`) |
| `POST` | `/api/tasks/` | Create task |
| `GET/PATCH/DELETE` | `/api/tasks/<id>/` | Retrieve / update / delete |
| `GET/POST` | `/api/tasks/<id>/comments/` | List or add comments |

---

## Running Tests

```bash
cd backend

# Run full suite with coverage
pytest

# Run a specific test file (partial runs fail the coverage gate unless --no-cov is passed)
pytest tests/test_tasks.py -v --no-cov

# Run only a specific test class
pytest tests/test_accounts.py::TestRegistration -v --no-cov
```

The tests read the same settings as the app, so either keep `backend/.env` in place or export `SECRET_KEY` and `DATABASE_URL` (see the `backend` job in `.github/workflows/ci.yml` for a working set). Coverage is enforced at **80%** minimum via `pytest.ini`. CI uploads the Cobertura report (`coverage.xml`) as a build artifact.

---

## Continuous Integration

`.github/workflows/ci.yml` runs on pushes to `main` and on pull requests:

- **backend** (Python 3.12, Redis service container)
  1. `flake8` on `apps/` and `config/` (max line length 120, migrations excluded)
  2. `python manage.py makemigrations --check` — fails if models and migrations are out of sync
  3. `pytest` against SQLite, with coverage XML uploaded as an artifact
- **frontend** (Node 22)
  1. `npm ci`
  2. `npm run lint`
  3. `npm run build`

The earlier GitLab pipeline in `.gitlab-ci.yml` (lint → test → Docker image build/push) is kept for reference; GitHub does not run it. The Docker image build/push stage has no GitHub Actions equivalent in this repository yet.

---

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `SECRET_KEY` | *(required)* | Django secret key |
| `DEBUG` | `False` | Enable debug mode (`.env.example` sets `True` for local development) |
| `ALLOWED_HOSTS` | `*` | Comma-separated hostnames the Django app will serve |
| `DATABASE_URL` | `sqlite:///db.sqlite3` | Database connection string |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis/Celery broker URL |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:5173` | Allowed CORS origins |
| `API_PROXY_TARGET` | `http://localhost:8000` | Frontend dev server only: backend URL that `/api` is proxied to |

---

## Project Highlights for Reviewers

- **Signal-driven side effects** — assignee change detection uses `pre_save` to snapshot the previous value, preventing false-positive notifications on unrelated saves.
- **Layered serializers** — `TaskListSerializer` inherits from `TaskSerializer` and strips nested comments for efficient list endpoints, keeping detail endpoints rich.
- **factory-boy fixtures** — tests use factories instead of raw `create()` calls, keeping test data DRY and readable.
- **Queryset security** — every view filters by `owner` or `members` before any other filter, so users can never enumerate objects they don't have access to.
- **React Query cache invalidation** — `useUpdateTask` also calls `setQueryData` for the specific task to provide an instant update in the detail view while background refetches keep the list in sync.
