# Worklog

A task management and predictive analytics application: sign in, manage
your tasks, see how many you complete per day, and get a forecast for the
next seven days.

- `frontend/`  React, TypeScript, Vite and Tabler UI. See `frontend/README.md`.
- `backend/`   Python 3.11, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL, Redis.

![Overview dashboard](docs/screenshots/03-overview.png)

## Quick start (Windows, PowerShell)

Requirements: Docker Desktop (WSL2 backend), Git, and for frontend work
Node.js 22.22 or newer. The backend needs nothing installed locally.

```powershell
cd D:\Projects\Worklog

# 1. Create .env and .env.test with freshly generated secrets (once)
powershell -ExecutionPolicy Bypass -File .\scripts\New-EnvFiles.ps1

# 2. Build and start: PostgreSQL, Redis, migrations, backend, Nginx
docker compose up --build --detach

# 3. Check
docker compose ps
```

Open http://127.0.0.1:8080 and register an account. The API's interactive
documentation is at http://127.0.0.1:8080/api/docs.

Stop with `docker compose down`. Add `--volumes` to delete the development
database as well.

Details: [Configuration and secrets](#configuration-and-secrets),
[Running the development stack](#running-the-development-stack),
[Tests](#tests).

## Documentation

| Topic | File |
| --- | --- |
| Requirements and where each is met | [docs/compliance-matrix.md](docs/compliance-matrix.md) |
| Architecture diagrams and database ERD | [docs/architecture.md](docs/architecture.md) |
| API reference; OpenAPI document | [docs/api.md](docs/api.md); [docs/openapi.json](docs/openapi.json) |
| Database schema and constraints | [docs/database-schema.md](docs/database-schema.md) |
| How frontend and backend fit together | [docs/frontend-integration.md](docs/frontend-integration.md) |
| Statistics, analytics and the forecasting method | [docs/analytics-and-forecasting.md](docs/analytics-and-forecasting.md) |
| Security design | [docs/security.md](docs/security.md) |
| Security audit (M5.3) | [docs/security-audit.md](docs/security-audit.md) |
| Measured performance and accuracy | [docs/performance-and-accuracy-report.md](docs/performance-and-accuracy-report.md); raw output in [docs/results/](docs/results/) |
| Benchmark and evaluation methods | [docs/forecast-performance.md](docs/forecast-performance.md); [docs/forecast-accuracy.md](docs/forecast-accuracy.md) |
| CI/CD | [docs/ci-cd.md](docs/ci-cd.md) |
| AWS EC2 deployment and rollback strategy | [docs/deployment-aws-ec2.md](docs/deployment-aws-ec2.md) |
| Screenshots | [docs/screenshots.md](docs/screenshots.md) |
| Known limitations | [docs/known-limitations.md](docs/known-limitations.md) |
| Interview preparation | [docs/interview-guide.md](docs/interview-guide.md) |

## Verification status

What has and has not actually been run. Update this table as you verify.

| Item | Status |
| --- | --- |
| Application, through Docker Compose and Nginx | Reported working on the owner's machine (M4) |
| Forecast benchmark and accuracy evaluation | Run on the owner's machine; results in `docs/results/` |
| Backend tests: 705 | Passed in the implementer's sandbox (PostgreSQL 16). To be confirmed in Docker |
| Frontend unit tests: 174 | Passed in the sandbox. To be confirmed locally |
| Browser tests: 18 | Passed eight consecutive runs in the sandbox, through Vite's proxy. To be confirmed through Nginx |
| Dependency scans | No known vulnerabilities on 8 December 2026 (sandbox). The frontend scan must be repeated against the local `package-lock.json` |
| `compose.bench.yaml` | Used on the owner's machine (M5.1, M5.2) |
| `compose.e2e.yaml` | Never started in the sandbox (no Docker). Confirm locally |
| GitHub Actions, GitLab CI/CD | **Written, never run** |
| AWS deployment | **Not deployed. Strategy only** |
| `scripts/Remove-ObsoleteFiles.ps1` | **Written, never run** (no PowerShell in the sandbox) |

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
├── Dockerfile              Stages: deps, test (+ benchmarks), runtime (non-root)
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
│   │   ├── clock.py        The current time, as an overridable dependency
│   │   ├── dates.py        Calendar days in a chosen time zone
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
│       ├── analytics/      /stats and /analytics; calculations.py is pure
│       └── forecasting/    /forecast; forecast.py is the pure method
├── benchmarks/             Not part of the application; test image only
│   ├── dataset.py          Reproducible synthetic users and tasks
│   ├── forecast_performance.py   Response times, before and after M5
│   └── forecast_accuracy.py      Holdout error against baselines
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
| `GET /api/stats` | Totals and average completion time. | 200, 401 |
| `GET /api/analytics` | Completions and distributions for 7, 30 or 90 days. | 200, 401, 422 |
| `GET /api/forecast` | Expected completions for the next seven days. | 200, 401, 422 |
| `GET /api/docs` | Interactive API documentation. Disabled when `WORKLOG_ENVIRONMENT=production`. | 200 |

## API

Thirteen endpoints under `/api`, listed above. Full reference with
request and response details, rules, errors and PowerShell examples:
[docs/api.md](docs/api.md). Machine-readable: [docs/openapi.json](docs/openapi.json).
Interactive: `http://127.0.0.1:8080/api/docs` while the stack runs.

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

Backend tests come in two tiers, described here. Frontend unit tests and
browser integration tests are described under
[Frontend tests](#frontend-tests) below.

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

## Frontend tests

**Unit and component tests** (Vitest) need nothing running:

```powershell
cd frontend
npm install
npm test
```

**Browser integration tests** (Playwright) drive a real browser against the
whole application. They use a third, separate Compose project
(`compose.e2e.yaml`, project `worklog-e2e`): its own containers, an
in-memory database, the `.env.test` credentials, and port 8081, so it can
run beside the development stack.

```powershell
docker compose --env-file .env.test -f compose.e2e.yaml up --build --detach
cd frontend
npx playwright install chromium     # first time only
npm run test:e2e
cd ..
docker compose --env-file .env.test -f compose.e2e.yaml down --volumes
```

| Compose file | Project | Purpose | Database | Published |
| --- | --- | --- | --- | --- |
| `compose.yaml` | `worklog` | Development | Named volume, kept | 8080, 8000 |
| `compose.test.yaml` | `worklog-test` | Backend test suite | In memory | none |
| `compose.e2e.yaml` | `worklog-e2e` | Browser tests | In memory | 8081 |
| `compose.bench.yaml` | `worklog-bench` | Benchmarks | Own volume, removed after | none |

## Continuous integration

`.github/workflows/ci.yml` and `.gitlab-ci.yml` run the same checks as the
commands in this README: lint, lockfile check, backend tests, frontend
tests, production image build, browser tests and dependency audits. Any
failing check fails the pipeline. Neither has been run yet; see
[docs/ci-cd.md](docs/ci-cd.md).

Both install only from the lockfiles, `backend/uv.lock` and
`frontend/package-lock.json`. Both files must be committed.

## Files left over from earlier packages

Extracting a newer ZIP over an older copy never deletes anything, so
files that were removed along the way (for example
`frontend\src\features\tasks\sampleTasks.ts`) can remain. The complete
list is `scripts\obsolete-files.txt`.

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\Remove-ObsoleteFiles.ps1 -WhatIf   # show
powershell -ExecutionPolicy Bypass -File .\scripts\Remove-ObsoleteFiles.ps1           # delete
```

The script deletes only files named in that list. CI fails if any of them
exists.

## Benchmarks

Two reproducible measurements of the forecast, run in a fourth isolated
Compose project with its own database (`worklog_bench`):

```powershell
# Response times before and after the M5 optimisation (several minutes)
docker compose --env-file .env.test -f compose.bench.yaml run --rm --build bench

# Forecast error against moving-average baselines (a few seconds)
docker compose --env-file .env.test -f compose.bench.yaml run --rm accuracy

docker compose --env-file .env.test -f compose.bench.yaml down --volumes
```

Both write their results to `docs\results\`. Nothing in that directory is
written by hand. Methods and limitations:
[docs/forecast-performance.md](docs/forecast-performance.md) and
[docs/forecast-accuracy.md](docs/forecast-accuracy.md).

`WORKLOG_FORECAST_AGGREGATION` (`sql` by default, or `python`) selects how
the forecast counts completions. `python` is the original implementation,
kept so the benchmark can measure it. Both give the same forecast.

## Frontend development server

`npm run dev` in `frontend\` serves the app with hot reload on
http://localhost:5173 and forwards `/api` to the backend published by
`docker compose up` on port 8000, so the development stack must be running.

## Migrations

The `migrate` service applies migrations on every `docker compose up`.
The schema and the reasoning behind it are in
[docs/database-schema.md](docs/database-schema.md). To create a new
migration after changing a model, run Alembic in a backend container with
the migrations folder mounted so the new file lands in your working tree:

```powershell
docker compose run --rm --volume "${PWD}\backend\alembic:/app/alembic" migrate alembic revision --autogenerate -m "describe the change"
```

## Third-party data

- IANA time zone database, through the `tzdata` Python package
  (Apache-2.0), so zone names resolve identically on Windows and Linux.

## Third-party services

- PostgreSQL 18 (PostgreSQL License).
- Redis 8.4, used unmodified as a separate service. Redis 8 is offered
  under RSALv2, SSPLv1 or AGPLv3, at the user's choice.
