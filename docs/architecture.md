# Architecture

Worklog is a single-page React application in front of a FastAPI modular
monolith, with PostgreSQL as the only source of truth and Redis used for
one thing: counting failed sign-in attempts.

The diagrams are Mermaid and render on GitHub and GitLab.

## Runtime

```mermaid
flowchart LR
    browser["Browser<br/>React single-page app"]

    subgraph host["Docker host (ports bound to 127.0.0.1 only)"]
        subgraph edge["network: edge"]
            nginx["frontend<br/>Nginx :8080<br/>static files + /api proxy"]
            api["backend<br/>FastAPI / uvicorn :8000"]
        end
        subgraph data["network: data (internal, no published ports)"]
            pg[("postgres<br/>PostgreSQL 18<br/>named volume")]
            redis[("redis<br/>Redis 8.4<br/>no persistence")]
        end
        migrate["migrate<br/>alembic upgrade head<br/>(runs once, then exits)"]
    end

    browser -- "HTTP 127.0.0.1:8080" --> nginx
    nginx -- "/api/* unchanged, adds X-Real-IP" --> api
    api -- "SQL (SQLAlchemy, psycopg)" --> pg
    api -- "login attempt counters only" --> redis
    migrate -- "schema migrations" --> pg
```

If the diagram above is not drawn, see the image: [diagrams/runtime.png](diagrams/runtime.png).

- **One origin.** The browser talks only to Nginx. `/api/...` is forwarded
  to the backend, so there is no CORS configuration.
- **Two networks.** `edge` carries browser-facing traffic. `data` is marked
  `internal`: PostgreSQL and Redis have no route to the host or the
  internet and publish no ports. Only the backend is on both.
- **Loopback only.** The published ports (8080 for the app, 8000 for
  direct API access during development) bind to `127.0.0.1`.
- **Migrations before start.** The `migrate` container must finish
  successfully before the backend starts.
- **Containers are restricted.** The backend runs as a non-root user with
  a read-only root filesystem, all capabilities dropped and
  `no-new-privileges`. Nginx uses the unprivileged image.

## Backend: layered modular monolith

One deployable process. Inside it, four business modules, each with the
same layers. A layer only calls the one below it.

```mermaid
flowchart TB
    subgraph app["FastAPI application (create_app)"]
        direction TB
        subgraph modules["modules/"]
            direction LR
            auth["auth<br/>register, login, me<br/>rate limiting"]
            tasks["tasks<br/>CRUD, search, filter,<br/>sort, pagination"]
            analytics["analytics<br/>/stats, /analytics"]
            forecasting["forecasting<br/>/forecast"]
        end
        core["core/<br/>settings, database session, Redis client,<br/>clock, dates, client IP"]
        errors["api/<br/>root router, error format, health"]
    end

    analytics -- "tasks.service" --> tasks
    forecasting -- "tasks.service" --> tasks
    tasks -- "CurrentUser dependency" --> auth
    analytics -- "CurrentUser" --> auth
    forecasting -- "CurrentUser" --> auth
    modules --> core
```

If the diagram above is not drawn, see the image: [diagrams/backend-modules.png](diagrams/backend-modules.png).

| Layer (file) | Responsibility | Knows about |
| --- | --- | --- |
| `router.py` | HTTP: paths, status codes, request and response models | FastAPI, the service |
| `schemas.py` | Validation and serialisation (Pydantic) | Nothing else |
| `service.py` | Business rules and transactions | The repository; no HTTP |
| `repository.py` | Database queries | SQLAlchemy |
| `models.py` | Tables | SQLAlchemy |
| `calculations.py`, `forecast.py` | Pure functions: no database, HTTP or clock | Nothing else |

- **Module boundaries.** Analytics and forecasting never query the `tasks`
  table themselves; they call `tasks.service`, where every query is
  restricted to the authenticated owner. Ownership is therefore enforced
  in one module.
- **Pure core.** The statistics and the forecasting method are plain
  functions of their inputs, which is what makes them testable without a
  database and reusable by the accuracy evaluation.
- **Synchronous.** SQLAlchemy sessions and endpoints are synchronous;
  FastAPI runs them in a thread pool. Simpler to reason about than async
  database access, at the cost of lower peak concurrency per process.
- **Why a monolith.** One team, one database, four small modules. Separate
  services would add network calls, deployment units and failure modes
  with nothing to gain at this size. The module boundaries are where a
  split would happen if it ever became necessary.

## Frontend

```mermaid
flowchart TB
    pages["pages/<br/>Overview, Tasks, Analytics, Forecast,<br/>Settings, Login, Register"]
    queries["features/*/...Queries.ts<br/>TanStack Query hooks:<br/>cache, loading, errors, invalidation"]
    apis["features/*/...Api.ts<br/>one function per endpoint;<br/>API shape to frontend shape"]
    client["lib/api/client.ts<br/>the only caller of fetch;<br/>token, error types, 401 handling"]
    authp["AuthProvider<br/>session, expiry timer,<br/>clears cache on sign-out"]
    storage[("sessionStorage<br/>access token")]

    pages --> queries --> apis --> client
    pages --> authp
    authp --> storage
    client -- "reads token" --> authp
    client -- "fetch /api/..." --> server["Nginx -> backend"]
```

If the diagram above is not drawn, see the image: [diagrams/frontend-layers.png](diagrams/frontend-layers.png).

Details: [frontend-integration.md](frontend-integration.md).

## Request walk-through: completing a task

```mermaid
sequenceDiagram
    actor User
    participant UI as React (Tasks page)
    participant API as FastAPI
    participant DB as PostgreSQL

    User->>UI: sets status to "Done", saves
    UI->>API: PATCH /api/tasks/{id} + Bearer token
    API->>API: verify token signature, expiry, issuer, audience
    API->>DB: SELECT user by id (active?)
    API->>DB: SELECT task WHERE id AND owner_id FOR UPDATE
    API->>DB: UPDATE status, completed_at = now()
    API-->>UI: 200 task
    UI->>UI: invalidate tasks, stats, analytics, forecast
    UI->>API: GET /api/tasks, /api/stats, ... (as each page needs them)
    API-->>UI: fresh data from PostgreSQL
```

If the diagram above is not drawn, see the image: [diagrams/request-complete-task.png](diagrams/request-complete-task.png).

## Sign-in and rate limiting

```mermaid
sequenceDiagram
    participant C as Client
    participant API as FastAPI
    participant R as Redis
    participant DB as PostgreSQL

    C->>API: POST /api/auth/login
    API->>R: Lua: both counters below limit? then increment both
    alt a limit is reached
        R-->>API: refused, seconds left
        API-->>C: 429 + Retry-After
    else Redis unreachable
        API-->>C: 503 (fail closed)
    else allowed
        API->>DB: SELECT user by email
        API->>API: verify Argon2id hash (real or dummy)
        alt wrong / unknown / inactive
            API-->>C: 401 (attempt stays counted)
        else correct
            API->>R: Lua: delete account counter, decrement IP counter
            API-->>C: 200 access token (30 minutes)
        end
    end
```

If the diagram above is not drawn, see the image: [diagrams/sign-in-rate-limiting.png](diagrams/sign-in-rate-limiting.png).

## Database

```mermaid
erDiagram
    USERS ||--o{ TASKS : owns

    USERS {
        uuid id PK
        varchar_254 email UK "lowercase, no whitespace"
        varchar_255 password_hash "Argon2id, never the password"
        boolean is_active "default true"
        timestamptz created_at
        timestamptz updated_at
    }

    TASKS {
        uuid id PK
        uuid owner_id FK "ON DELETE CASCADE"
        varchar_200 title "not blank"
        text description "nullable"
        varchar_20 status "todo | in-progress | done"
        varchar_20 priority "low | medium | high"
        timestamptz created_at
        timestamptz updated_at
        timestamptz completed_at "set exactly when status is done"
    }
```

If the diagram above is not drawn, see the image: [diagrams/database-erd.png](diagrams/database-erd.png).

Indexes on `tasks`: `(owner_id, created_at)` for listing, and
`(owner_id, completed_at)` for the forecast's daily counts. Constraints,
defaults and the reasoning behind them:
[database-schema.md](database-schema.md).

## Environments

Four Compose projects that share nothing (separate containers, networks,
volumes and credentials):

| File | Project | Purpose | Database | Published ports |
| --- | --- | --- | --- | --- |
| `compose.yaml` | `worklog` | Development | `worklog`, named volume | 8080, 8000 |
| `compose.test.yaml` | `worklog-test` | Backend tests | `worklog_test`, in memory | none |
| `compose.e2e.yaml` | `worklog-e2e` | Browser tests | `worklog_test`, in memory | 8081 |
| `compose.bench.yaml` | `worklog-bench` | Benchmarks | `worklog_bench`, own volume | none |

Destructive test and benchmark code checks the name of the database it is
actually connected to before touching anything.

## Technology

| Concern | Choice |
| --- | --- |
| Frontend | React 19, TypeScript, Vite, React Router, TanStack Query |
| UI | Tabler (Bootstrap 5), Tabler outline icons, ApexCharts |
| Backend | Python 3.11, FastAPI, SQLAlchemy 2 (sync), Alembic, Pydantic |
| Data | PostgreSQL 18; Redis 8.4 for login rate limiting only |
| Security | Argon2id (argon2-cffi), JWT HS256 (PyJWT) |
| Tests | Pytest, Vitest and Testing Library, Playwright |
| Delivery | Docker, Docker Compose, GitHub Actions, GitLab CI/CD |
