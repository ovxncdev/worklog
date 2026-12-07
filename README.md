# Worklog

A task management and predictive analytics application.

- `frontend/`  React, TypeScript, Vite and Tabler UI. See `frontend/README.md`.
- `backend/`   Python 3.11, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL, Redis.

Current backend state: **M3.3 — authentication and security.** Users can
register, log in and fetch their own account. Passwords are hashed with
Argon2id, sessions are 30-minute JWT access tokens, and failed logins are
rate limited through Redis. See [docs/security.md](docs/security.md) and
[docs/database-schema.md](docs/database-schema.md). There are no task,
analytics or forecasting endpoints yet, and the frontend still runs on its
mock data and does not call the API.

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
│   │   └── health.py       /api/health/live and /api/health/ready
│   └── modules/            One package per business module
│       ├── auth/           User model, schemas, router, service,
│       │                   repository, security (Argon2id, JWT),
│       │                   rate_limit (Redis), dependencies (CurrentUser)
│       ├── tasks/          models.py: Task, TaskStatus, TaskPriority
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
| `GET /api/docs` | Interactive API documentation. Disabled when `WORKLOG_ENVIRONMENT=production`. | 200 |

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
