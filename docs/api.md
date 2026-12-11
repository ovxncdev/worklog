# API reference

REST over JSON, under `/api`. The frontend uses exactly this API and
nothing else.

- **Interactive documentation:** `http://127.0.0.1:8080/api/docs` (Swagger
  UI) while the stack is running. Disabled when
  `WORKLOG_ENVIRONMENT=production`.
- **Machine-readable:** [openapi.json](openapi.json), exported from the
  application (`create_app().openapi()`). It is the authoritative
  description of every field; this page explains behaviour.

## Conventions

- **Authentication:** `Authorization: Bearer <access token>` on everything
  except health, register and login. A token is accepted only in that
  header.
- **Ownership:** every task and every statistic belongs to the signed-in
  user. No request names a user; the server takes it from the token.
- **Timestamps** are UTC, ISO 8601. **Calendar dates** (`YYYY-MM-DD`) are
  in the time zone sent as `tz`.
- **Errors** always have the shape `{"detail": ...}`. `detail` is a
  string, or for `422` a list of `{"loc", "type", "msg"}` objects. The
  rejected value is never echoed.

| Status | Meaning |
| --- | --- |
| `401` | Missing, invalid or expired token, or wrong credentials on login |
| `404` | No such task, or it belongs to someone else (indistinguishable) |
| `409` | Email address already registered |
| `422` | Request failed validation |
| `429` | Too many failed sign-in attempts; see `Retry-After` |
| `503` | Sign-in temporarily unavailable (rate limiter unreachable), or not ready |

## Endpoints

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

## Authentication

### `POST /api/auth/register`

```json
{ "email": "user@example.com", "password": "at least 8 characters" }
```

- Email: a valid address, at most 254 characters; stored lowercased.
- Password: 8 to 128 characters.
- `201` with the account (`id`, `email`, `is_active`, `created_at`). Never
  a password or hash. Does not sign in: call login next.
- `409` if the address is already registered. `422` for invalid input.

### `POST /api/auth/login`

```json
{ "email": "user@example.com", "password": "..." }
```

- `200`: `{"access_token": "...", "token_type": "bearer", "expires_in": 1800}`.
  `expires_in` is in **seconds**.
- `401` `{"detail": "Incorrect email address or password."}` for an unknown
  address, a wrong password and a deactivated account alike.
- `429` with `Retry-After` (seconds) after 5 failures for one account or 20
  from one address within 15 minutes. Applies to a correct password too.
- `503` with `Retry-After: 30` if the rate limiter cannot be reached.

### `GET /api/auth/me`

The signed-in account, same shape as the register response. `401` if the
token is not valid or the account no longer exists or is deactivated.

There is no logout endpoint: the client discards the token, which expires
30 minutes after it was issued.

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
| `429`, `503` | `{"detail": "..."}` | Login only; see [security.md](security.md) |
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

## Statistics, analytics and forecast API

Three read-only endpoints over the signed-in user's own tasks. All need
`Authorization: Bearer <token>`. Definitions, assumptions and limitations
are in [docs/analytics-and-forecasting.md](analytics-and-forecasting.md).

| Endpoint | Query parameters |
| --- | --- |
| `GET /api/stats` | none |
| `GET /api/analytics` | `days`: `7`, `30` (default) or `90`. `tz`: IANA time zone, default `UTC` |
| `GET /api/forecast` | `tz`: IANA time zone, default `UTC` |

**Time zone.** Calendar days are counted in `tz`. Send the browser's zone
(for example `America/Toronto`) so days match what the user sees. The
response echoes it as `timezone`, and every date in the response is a
calendar date in that zone.

**`GET /api/stats`** returns `total_tasks`, `completed_tasks`,
`pending_tasks` (everything not done), `average_completion_seconds` (mean
creation-to-completion time, `null` when nothing is completed) and
`status_distribution`.

**`GET /api/analytics`** returns, for the last `days` days ending today:

- `completions`: tasks completed per day, by completion date. Exactly
  `days` entries, oldest first, zero days included. `completed_count` is
  their sum.
- `status_distribution` and `priority_distribution`: tasks *created* in the
  window, by current status and priority. `created_count` is their basis.

**`GET /api/forecast`** returns:

- `method`: `weekday_average`, `overall_average` or `insufficient_history`.
- `history`: the observations used, completions per complete day ending
  yesterday (at most 56 days, zero days included).
- `today`: completions so far today. Reported, but never used for training.
- `predictions`: the next seven days starting tomorrow, each with `date`,
  `weekday` and `predicted`.
- `predicted_total` and `daily_average`: sum and mean of the predictions.

With fewer than 7 complete days of history there is no forecast:
`predictions` is empty and the two totals are `null`. With 7 to 13 days the
overall daily average is used; from 14 days, the average for each weekday.
No confidence or accuracy figure is returned, because none is computed.

```powershell
$tz = [uri]::EscapeDataString("America/Toronto")
Invoke-RestMethod -Uri "$api/stats" -Headers $auth
Invoke-RestMethod -Uri "$api/analytics?days=30&tz=$tz" -Headers $auth
Invoke-RestMethod -Uri "$api/forecast?tz=$tz" -Headers $auth
```

## Health

| Endpoint | Purpose |
| --- | --- |
| `GET /api/health/live` | The process is running. Touches no dependency. Always `200` `{"status": "ok"}` |
| `GET /api/health/ready` | PostgreSQL and Redis can be reached. `200`, or `503` naming the failed check |
