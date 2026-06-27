# TaskManager — Full-Stack Django + React Application

A production-grade task management platform demonstrating Python and Django engineering.

## Tech Stack

| Layer | Technology |
|---|---|
| Backend API | Django 4.2, Django REST Framework |
| Auth | JWT via `djangorestframework-simplejwt` |
| Async tasks | Celery + Redis |
| Database | PostgreSQL (SQLite for local dev) |
| Frontend | React 18, Vite, React Query, Axios |
| Containerisation | Docker + Docker Compose |
| CI | GitLab CI (lint → test → build) |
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
│       ├── hooks/          # React Query hooks + Auth context
│       └── pages/          # Dashboard, Project board, Task detail
├── docker-compose.yml
└── .gitlab-ci.yml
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

# 2. Start all services
docker compose up --build

# 3. In a separate terminal, create a superuser (optional)
docker compose exec backend python manage.py createsuperuser
```

- **API**: http://localhost:8000/api/
- **React app**: http://localhost:5173
- **Django admin**: http://localhost:8000/admin/

---

## Local Development (without Docker)

### Backend

```bash
cd backend

# Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env — at minimum set DATABASE_URL and REDIS_URL

# Run migrations
python manage.py migrate

# Start the dev server
python manage.py runserver
```

Start a Celery worker (requires Redis running locally):
```bash
celery -A config worker --loglevel=info
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

---

## API Reference

### Authentication

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/auth/token/` | Obtain JWT tokens (`email` + `password`) |
| `POST` | `/api/auth/token/refresh/` | Refresh access token |
| `POST` | `/api/accounts/register/` | Register new user |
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

# Run a specific test file
pytest tests/test_tasks.py -v

# Run only a specific test class
pytest tests/test_accounts.py::TestRegistration -v
```

Coverage is enforced at **80%** minimum via `pytest.ini`. The CI pipeline uploads a Cobertura coverage report.

---

## GitLab CI Pipeline

The `.gitlab-ci.yml` defines three stages:

1. **lint** — `flake8` checks `apps/` and `config/` (max line length 120, migrations excluded)
2. **test** — spins up a Redis service container, installs dependencies, runs `pytest` with coverage reporting
3. **build** — builds the Docker image; pushes to GitLab Container Registry on merges to `main`

---

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `SECRET_KEY` | *(required)* | Django secret key |
| `DEBUG` | `False` | Enable debug mode |
| `DATABASE_URL` | `sqlite:///db.sqlite3` | Database connection string |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis/Celery broker URL |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:5173` | Allowed CORS origins |

---

## Project Highlights for Reviewers

- **Signal-driven side effects** — assignee change detection uses `pre_save` to snapshot the previous value, preventing false-positive notifications on unrelated saves.
- **Layered serializers** — `TaskListSerializer` inherits from `TaskSerializer` and strips nested comments for efficient list endpoints, keeping detail endpoints rich.
- **factory-boy fixtures** — tests use factories instead of raw `create()` calls, keeping test data DRY and readable.
- **Queryset security** — every view filters by `owner` or `members` before any other filter, so users can never enumerate objects they don't have access to.
- **React Query cache invalidation** — `useUpdateTask` also calls `setQueryData` for the specific task to provide an instant update in the detail view while background refetches keep the list in sync.
