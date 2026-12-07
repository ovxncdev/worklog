# Worklog

A task management and predictive analytics application.

- `frontend/`  React, TypeScript, Vite and Tabler UI. See `frontend/README.md`.
- `backend/`   Python 3.11, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL, Redis.

Current backend state: **M3.4 — task CRUD and ownership.** Signed-in users
can create, list, read, update and delete their own tasks, with search,
filtering, sorting and pagination. Every task query is scoped to its owner
in SQL. The contract is in [Tasks API](#tasks-api) below and, interactively,
at `/api/docs`. See also [docs/security.md](docs/security.md) and
[docs/database-schema.md](docs/database-schema.md). There are no
statistics, analytics or forecasting endpoints yet, and the frontend still
runs on its mock data and does not call the API.

## Architecture

```
Browser
  │  http://127.0.0.1:8080
  ▼
frontend   Nginx: serves the built React app, proxies /api/ to the backend
  │  http://backend:8000        (network: edge)
  ▼
backend    FastAPI
  │                              (network: data, internal)
  ├──▶ postgres   persistent source of truth, named volume
  └──▶ redis      login rate-limiting counters only, no persistence
```

- **Same origin.** The browser talks only to Nginx. `/api/...` is forwarded
  to the backend unchanged, so no CORS configuration exists or is needed.
- **Two networks.** `edge` carries frontend-to-backend traffic and is the
  only network with published ports. `data` is marked `internal`: PostgreSQL
  and Redis have no route to the host or the internet and publish no ports.
- **Loopback only.** The two published ports bind to `127.0.0.1`.
- **Migrations** run as a one-shot `migrate` container before the backend
  starts.

### Backend: layered modular monolith

```
backend/
├── pyproject.toml          Dependencies and tool configuration (uv)
├── uv.lock                 Exact pinned versions; commit this file
├── .python-version         3.11
├── Dockerfile              Stages: deps, test, runtime (non-root)
├── alembic.ini             No credentials; the URL comes from settings
├── alembic/
│   ├── env.py              Uses the application's settings and engine
│   ├── script.py.mako      Template for new migrations
│   └── versions/           Migration scripts
├── src/worklog/
│   ├── main.py             Application factory: create_app()
│   ├── models.py           Imports every ORM model (one registry)
│   ├── core/               Shared infrastructure
│   │   ├── config.py       Pydantic settings from WORKLOG_* variables
│   │   ├── database.py     Declarative Base, engine, session dependency
│   │   ├── models.py       Shared columns: UUID primary key, timestamps
│   │   ├── redis.py        Redis client (rate limiting only)
│   │   └── client_ip.py    Client address; which proxy headers to believe
│   ├── api/
│   │   ├── router.py       Root router mounted at /api
│   │   ├── errors.py       Standard error format and exception handlers
│   │   └── health.py       /api/health/live and /api/health/ready
│   └── modules/            One package per business module
│       ├── auth/           User model, schemas, router, service,
│       │                   repository, security (Argon2id, JWT),
│       │                   rate_limit (Redis), dependencies (CurrentUser)
│       ├── tasks/          Task model, schemas, router, service,
│       │                   repository (every query scoped to an owner)
│       ├── analytics/      (empty)
│       └── forecasting/    (empty)
└── tests/
    ├── unit/               No services needed
    └── integration/        Need the isolated test PostgreSQL and Redis
```

Each module will contain the same layers, with dependencies pointing one
way: `router` (HTTP) → `service` (business rules) → `repository` (queries) →
`models` (ORM). A module's code may call another module's service, never its
repository. Models may reference each other by name for foreign keys and
relationships. `core` knows nothing about the modules.

Design choices in this milestone:

- **Synchronous SQLAlchemy with psycopg 3.** Endpoints are plain functions
  that FastAPI runs in worker threads. This is simpler to read, test and
  migrate than the async stack and is ample for this workload. The cost is
  lower peak concurrency per process than async I/O would give.
- **Application factory.** `create_app(settings)` builds the app, so tests
  construct it with their own settings and nothing is read at import time.
- **Lazy connections.** Starting the app opens no connections; readiness
  reports whether PostgreSQL and Redis can be reached.

### Endpoints

| Path | Purpose | Responses |
| --- | --- | --- |
| `GET /api/health/live` | Is the process running? Touches no dependency. | 200 |
| `GET /api/health/ready` | Can it serve requests? Checks PostgreSQL and Redis. | 200, or 503 naming the failed check |
| `POST /api/auth/register` | Create an account. | 201, 409, 422 |
| `POST /api/auth/login` | Exchange credentials for a 30-minute access token. | 200, 401, 429, 503 |
| `GET /api/auth/me` | The signed-in account. Needs `Authorization: Bearer`. | 200, 401 |
| `POST /api/tasks` | Create a task. | 201, 401, 422 |
| `GET /api/tasks` | List, search, filter, sort and page your tasks. | 200, 401, 422 |
| `GET /api/tasks/{id}` | One task. | 200, 401, 404, 422 |
| `PATCH /api/tasks/{id}` | Change some fields of a task. | 200, 401, 404, 422 |
| `DELETE /api/tasks/{id}` | Delete a task. | 204, 401, 404, 422 |
| `GET /api/docs` | Interactive API documentation. Disabled when `WORKLOG_ENVIRONMENT=production`. | 200 |

## Tasks API

All task endpoints need `Authorization: Bearer <token>` from
`POST /api/auth/login`. The same contract, with schemas and a "Try it out"
button, is served by Swagger UI at http://127.0.0.1:8080/api/docs (use
**Authorize** to paste the token).

### The task object

```json
{
  "id": "0b8f4a52-6a56-4c0e-9d5b-0e1f0c7a9a11",
  "title": "Write the project report",
  "description": "Cover methodology and results.",
  "status": "in-progress",
  "priority": "high",
  "created_at": "2026-12-07T15:04:05.123456Z",
  "updated_at": "2026-12-07T15:10:42.654321Z",
  "completed_at": null
}
```

| Field | Type | Set by | Rules |
| --- | --- | --- | --- |
| `id` | UUID | server | |
| `title` | string | client | Required. Trimmed; 1 to 200 characters |
| `description` | string or null | client | Up to 10,000 characters. Blank is stored as null |
| `status` | string | client | `todo` (default), `in-progress`, `done` |
| `priority` | string | client | `low`, `medium` (default), `high` |
| `created_at` | UTC timestamp | server | |
| `updated_at` | UTC timestamp | server | Changes whenever the task changes |
| `completed_at` | UTC timestamp or null | server | Present exactly when `status` is `done` |

The owner is not part of the object: it is always the signed-in user.

### Endpoints

**`POST /api/tasks`** creates a task. Body: `title`, and optionally
`description`, `status`, `priority`. Returns `201` with the task and a
`Location` header.

**`GET /api/tasks`** returns one page of your tasks:

```json
{ "items": [ ... ], "total": 37, "page": 1, "page_size": 10, "pages": 4 }
```

| Query parameter | Default | Allowed |
| --- | --- | --- |
| `search` | none | Up to 200 characters. Case-insensitive match anywhere in the title; `%` and `_` are literal |
| `status` | none | `todo`, `in-progress`, `done` |
| `priority` | none | `low`, `medium`, `high` |
| `sort` | `created_at` | `created_at`, `updated_at`, `completed_at`, `title`, `status`, `priority` |
| `order` | `desc` | `asc`, `desc` |
| `page` | `1` | 1 to 10,000 |
| `page_size` | `10` | 1 to 100 |

- Search and filters combine with AND. `total` and `pages` count the
  matches, not all tasks.
- `status` and `priority` sort in workflow order (todo, in-progress, done;
  low, medium, high), not alphabetically. `title` sorts case-insensitively.
  With `completed_at`, unfinished tasks come last in both directions.
- Ordering is deterministic: ties are broken by `created_at` (newest
  first) and then by `id`, so paging never repeats or skips a task.
- A page past the end returns `200` with empty `items`.
- Unknown query parameters are rejected with `422`.

**`GET /api/tasks/{id}`** returns one task.

**`PATCH /api/tasks/{id}`** changes the fields you send and leaves the rest.
At least one field is required. `title`, `status` and `priority` cannot be
null; `description` can be set to null to clear it.

**`DELETE /api/tasks/{id}`** returns `204` with no body.

### Rules

- **Ownership.** A task that belongs to someone else is treated exactly
  like one that does not exist: `404` `{"detail": "Task not found."}`, for
  read, update and delete alike. The check is part of the SQL `WHERE`
  clause, not a comparison made after loading the row.
- **Server-managed fields.** `id`, `owner_id`, `created_at`, `updated_at`
  and `completed_at` cannot be sent in a create or update body. Any of
  them, or any unknown field, rejects the whole request with `422`
  (`extra_forbidden`); nothing is partially applied.
- **Completion time.** `completed_at` follows `status`:

  | Change | `completed_at` |
  | --- | --- |
  | Created as `done`, or becomes `done` | Set to the current time |
  | Already `done` and edited (any field, or `status: done` again) | Kept unchanged |
  | Moves from `done` to `todo` or `in-progress` | Cleared |
  | Completed again after reopening | Set to the new current time |

- **Transactions.** Each request is one database transaction. Updates and
  deletes lock the row first, so two simultaneous changes to one task are
  applied one after the other.

### Errors

Every error from every endpoint has the same shape.

| Status | Body | When |
| --- | --- | --- |
| `401` | `{"detail": "Not authenticated."}` | No token, or an invalid or expired one. Checked before validation |
| `404` | `{"detail": "Task not found."}` | No such task for this user |
| `422` | `{"detail": [{"loc": ["body", "title"], "type": "...", "msg": "..."}]}` | Invalid body, query parameter or id. One entry per problem; submitted values are never echoed |
| `429`, `503` | `{"detail": "..."}` | Login only; see [docs/security.md](docs/security.md) |
| `500` | `{"detail": "Internal server error."}` | Unexpected failure. Details go to the server log only |

### Example (PowerShell)

```powershell
$api = "http://127.0.0.1:8080/api"
$login = @{ email = "me@example.com"; password = "<your-password>" } | ConvertTo-Json
$token = (Invoke-RestMethod -Method Post -Uri "$api/auth/login" -ContentType "application/json" -Body $login).access_token
$auth = @{ Authorization = "Bearer $token" }

$task = Invoke-RestMethod -Method Post -Uri "$api/tasks" -Headers $auth -ContentType "application/json" `
  -Body (@{ title = "Write the report"; priority = "high" } | ConvertTo-Json)
Invoke-RestMethod -Method Patch -Uri "$api/tasks/$($task.id)" -Headers $auth -ContentType "application/json" `
  -Body (@{ status = "done" } | ConvertTo-Json)
Invoke-RestMethod -Uri "$api/tasks?status=done&sort=completed_at&order=desc" -Headers $auth
Invoke-RestMethod -Method Delete -Uri "$api/tasks/$($task.id)" -Headers $auth
```

## Configuration and secrets

No credential is hardcoded anywhere. Compose reads them from `.env`; a
missing value stops `docker compose` with an error, and the backend refuses
to start without its passwords.

| File | Committed | Purpose |
| --- | --- | --- |
| `.env.example` | yes | Template, no secrets |
| `.env` | no | Development stack |
| `.env.test` | no | Isolated test stack, different secrets |

Create both local files with freshly generated secrets:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\New-EnvFiles.ps1
```

Each secret is 32 bytes from the operating system's cryptographic random
number generator, as 64 hex characters. The script never overwrites an
existing file: PostgreSQL stores its password in the data volume on first
start, so a regenerated `.env` would no longer match the database.

Run the same command again after an update that introduces a new secret
(M3.3 added `JWT_SECRET`). For a file that already exists it only appends
the secrets that are missing and leaves every existing line untouched.

Manual alternative: copy `.env.example` to `.env`, then generate each value
with the command below and paste it in. Repeat for `.env.test`, with
`POSTGRES_DB=worklog_test`.

```powershell
$b = New-Object byte[] 32; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b); -join ($b | ForEach-Object { $_.ToString('x2') })
```

To change the PostgreSQL password later you must either change it inside
PostgreSQL as well, or delete the development database with
`docker compose down --volumes` and start fresh.

### Variables

| Variable (in `.env`) | Used by | Notes |
| --- | --- | --- |
| `WORKLOG_FRONTEND_PORT` | Compose | Host port for the frontend, default 8080 |
| `WORKLOG_BACKEND_PORT` | Compose | Host port for the API, default 8000 |
| `POSTGRES_DB`, `POSTGRES_USER` | postgres, backend | |
| `POSTGRES_PASSWORD` | postgres, backend | Secret, required |
| `REDIS_PASSWORD` | redis, backend | Secret, required |
| `JWT_SECRET` | backend | Secret, required, at least 32 bytes. Signs access tokens |

Compose passes these to the backend as `WORKLOG_POSTGRES_*`,
`WORKLOG_REDIS_*`, `WORKLOG_JWT_SECRET` and `WORKLOG_ENVIRONMENT`, which is
what `backend/src/worklog/core/config.py` reads. Compose also sets
`WORKLOG_TRUSTED_PROXY_HOSTS=frontend`, so the backend believes the
`X-Real-IP` header only from the Nginx container. Token lifetime and the
rate limits have defaults in `config.py` and can be overridden the same way.

## Running the development stack

```powershell
docker compose up --build --detach
docker compose ps
```

- Frontend: http://127.0.0.1:8080
- API through the proxy: http://127.0.0.1:8080/api/health/ready
- API directly: http://127.0.0.1:8000/api/health/ready

```powershell
docker compose logs --follow backend   # follow logs
docker compose down                    # stop; the database volume is kept
docker compose down --volumes          # stop and DELETE the development database
```

## Tests

Two tiers.

**Unit tests** need no services and run on the host with uv:

```powershell
cd backend
uv sync
uv run pytest -m "not integration"
```

**The full suite** runs in the isolated test stack, a separate Compose
project with its own containers, network and credentials:

```powershell
docker compose --env-file .env.test -f compose.test.yaml run --rm --build tests
docker compose --env-file .env.test -f compose.test.yaml down --volumes
```

How the test database is kept apart from development data:

- A different Compose project (`worklog-test`), so different containers and
  a different network from the `worklog` project.
- No volume: the test PostgreSQL keeps its data in memory and starts empty
  on every run.
- Different credentials (`.env.test`) and a different database name
  (`worklog_test`).
- No published ports.
- The integration tests refuse to run unless `WORKLOG_ENVIRONMENT` is `test`
  and the configured database name is exactly `worklog_test`.
- Before anything destructive (migrations, truncation, test writes) the
  suite also asks PostgreSQL which database the connection is really on,
  with `SELECT current_database()`, and aborts unless it is `worklog_test`.
  Alembic is given that same verified connection instead of opening its own.
- Schema tests build the database with the real migrations, and each test
  runs inside a transaction that is rolled back, so no rows are left behind.
- API tests commit real transactions, so they empty the tables and delete
  their own rate-limit keys before and after each test. They never run
  `FLUSHDB`.

## Migrations

The `migrate` service applies migrations on every `docker compose up`.
The schema and the reasoning behind it are in
[docs/database-schema.md](docs/database-schema.md). To create a new
migration after changing a model, run Alembic in a backend container with
the migrations folder mounted so the new file lands in your working tree:

```powershell
docker compose run --rm --volume "${PWD}\backend\alembic:/app/alembic" migrate alembic revision --autogenerate -m "describe the change"
```

## Third-party services

- PostgreSQL 18 (PostgreSQL License).
- Redis 8.4, used unmodified as a separate service. Redis 8 is offered
  under RSALv2, SSPLv1 or AGPLv3, at the user's choice.
