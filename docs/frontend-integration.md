# Frontend integration

How the React frontend talks to the FastAPI backend: the request path, where
state lives, how a session starts and ends, and how each page gets its data.

## Request path

```
Browser ──▶ same origin ──▶ /api/... ──▶ backend
            (Nginx in Docker, or Vite's proxy in `npm run dev`)
```

- The frontend only ever calls relative URLs under `/api`. There is no API
  base URL to configure and no CORS, in any environment.
- In Docker, Nginx serves the built app and forwards `/api/` to the backend
  (`frontend/nginx/default.conf`).
- With `npm run dev` or `npm run preview`, Vite forwards `/api` to
  `http://127.0.0.1:8000`, the backend port published by
  `docker compose up`. Override with `VITE_API_PROXY_TARGET`.

## Layers

```
pages/                    lay out data; hold only UI state (filters, dialogs)
  │ use
features/*/…Queries.ts    TanStack Query hooks: caching, loading, errors
  │ call
features/*/…Api.ts        one function per endpoint; API shape ⇄ frontend shape
  │ call
lib/api/client.ts         fetch, the access token, error types, 401 handling
```

- **`lib/api/client.ts`** is the only code that calls `fetch`. It attaches
  the access token, turns every failure into `ApiError` (the server
  answered with an error) or `NetworkError` (no answer), and reports a
  rejected token.
- **`…Api.ts`** files are the only code that knows the API's field names.
  They translate `snake_case` to `camelCase`, a null description to an
  empty string, and date strings to dates.
- **`…Queries.ts`** files wrap those functions in query and mutation hooks.
- **Pages and components** never see a URL, a token or an API field name.

## Server state: TanStack Query

Everything that comes from the server lives in the TanStack Query cache,
not in React state or context. The temporary in-memory task store from M2
(`TasksProvider`, `sampleTasks.ts`) is gone.

| Query key | Endpoint | Used by |
| --- | --- | --- |
| `['tasks', 'list', request]` | `GET /api/tasks` | Tasks, Overview (recent tasks) |
| `['stats']` | `GET /api/stats` | Overview |
| `['analytics', days, timeZone]` | `GET /api/analytics` | Overview (30 days), Analytics |
| `['forecast', timeZone]` | `GET /api/forecast` | Forecast |

- **Refresh after changes.** Creating, updating or deleting a task
  invalidates all four key families (`invalidateTaskData` in
  `lib/queryClient.ts`). Whatever page is shown next refetches from the
  server; nothing is patched locally, so the numbers on screen are always
  the server's.
- **Freshness.** Data is treated as fresh for 10 seconds, so moving between
  pages does not refetch what was just loaded. It is refetched when stale
  and the page is opened, or when the browser tab regains focus.
- **Retries.** Client errors (4xx) are never retried. Network and server
  errors are retried once.

This is one new runtime dependency, `@tanstack/react-query` (MIT). The
alternative was hand-written fetch-in-effect hooks plus an invalidation
mechanism, which would have re-implemented the same thing less reliably.

## Authentication

### Flow

1. **Sign in.** `POST /api/auth/login` returns a 30-minute access token.
   The frontend then calls `GET /api/auth/me` with it to get the account.
   Only when both succeed is the session stored.
2. **Register.** `POST /api/auth/register`, then the sign-in flow with the
   same details (the API does not sign in on registration).
3. **Each request.** The API client adds `Authorization: Bearer <token>`.
4. **Page load.** If a token is stored and not past its expiry time, it is
   confirmed with `GET /api/auth/me`. Until that answers, protected pages
   show a spinner rather than content or the login form.

The UI depends only on the `AuthService` interface
(`features/auth/authService.ts`). The implementation is
`apiAuthService.ts`, chosen in `main.tsx`. The M2 mock service, its
in-memory accounts and the demo credentials on the login page have been
removed.

### Where the token is kept

In `sessionStorage`, under `worklog.session`, as the token, its expiry time
and the sign-in time. Never a password, never `localStorage`, never a
cookie.

| Option | Survives reload | Cleared on tab close | Readable by injected script |
| --- | --- | --- | --- |
| Memory only | no | yes | harder |
| **`sessionStorage` (chosen)** | yes | yes | yes |
| `localStorage` | yes | no | yes |
| HttpOnly cookie | yes | configurable | no |

- Memory-only would sign the user out on every reload, because the API has
  no refresh token to restore the session with.
- An HttpOnly cookie would keep the token away from scripts, but needs
  backend changes (set the cookie, add CSRF protection) that are outside
  this milestone.
- The accepted risk: a cross-site scripting bug could read the token.
  Mitigations: React escapes rendered text, the app uses no
  `dangerouslySetInnerHTML`, the token lasts 30 minutes, and it is gone
  when the tab closes. A Content-Security-Policy header is a sensible
  hardening step for M5.

### How a session ends

| Cause | Detected by | Result |
| --- | --- | --- |
| The user signs out | Settings page | Login page; next sign-in starts at Overview |
| The token's expiry time arrives | A timer set when the session starts | Login page with "Your session has expired"; signing in returns to the same page |
| The server rejects the token (401) | The API client, on any request | Same as expiry |

In all three cases the same function runs (`endSession` in
`AuthProvider.tsx`): the stored token is removed and the **entire query
cache is cleared**, so nothing fetched for one user can be shown to the
next person who signs in on that browser. Component state (filters, open
dialogs) is discarded because the application shell unmounts.

There is no server-side logout: the API has no such endpoint. Signing out
makes this browser forget the token; the token itself stays valid until it
expires.

A `401` from the login form (wrong password) is not treated as an expired
session: only a `401` on a request that carried the stored token is.

### Errors shown to the user

| Situation | Where | Message |
| --- | --- | --- |
| Empty or malformed field | Under the field | Client-side check, before any request |
| Wrong email or password (401) | Above the form | "The email address or password is incorrect." |
| Rate limited (429) | Above the form | "Too many failed sign-in attempts. Try again in 14 minutes." (from `Retry-After`) |
| Rate limiter unavailable (503) | Above the form | "Sign-in is temporarily unavailable. Try again in 30 seconds." |
| Email already registered (409) | Under the email field | "An account with this email address already exists." |
| Field rejected by the server (422) | Under that field | The server's message |
| Server unreachable | Above the form | "Could not reach the server. Check your connection and try again." |

### Route protection

`RequireAuth` and `GuestOnly` decide what the UI shows. They are a
convenience, not a security boundary: every API request is authenticated
and scoped to its user by the backend, whatever the frontend does.

## Tasks

- Search, status and priority filters, sorting and pagination are all done
  by the server. The Tasks page builds a request and renders the response;
  the client-side filter, sort and paginate functions from M2 are removed.
- Search waits 300 ms after the last keystroke before sending a request.
- Create and edit keep the modal open, with the button in its loading
  state, until the server answers. On failure the reason is shown in the
  modal and what was typed is kept.
- Ownership is not handled in the frontend at all. No request contains an
  owner; the backend takes it from the token and returns only that user's
  tasks.
- The status values are the API's: `todo`, `in-progress`, `done`. The
  frontend's earlier `in_progress` was changed to match; no translation
  layer exists.

## Dashboard, analytics and forecast

| Page | Data |
| --- | --- |
| Overview: four statistics, status donut | `GET /api/stats` |
| Overview: completions chart | `GET /api/analytics?days=30` |
| Overview: recent tasks | `GET /api/tasks?sort=created_at&order=desc&page_size=5` |
| Analytics | `GET /api/analytics?days=7|30|90` |
| Forecast | `GET /api/forecast` |

- **No calculations in the browser.** The M2 modules that computed
  statistics, analytics and the forecast from task records
  (`taskStats.ts`, `forecast.ts`) are deleted. The frontend only formats
  and displays what the API returns.
- **Seconds, not milliseconds.** The API reports
  `average_completion_seconds`. The formatter is named
  `formatDurationSeconds` and takes seconds; the M2 formatter took
  milliseconds. Token lifetime (`expires_in`) is also in seconds and is
  converted once, in `apiAuthService.ts`. Both conversions have tests.
- **Time zone.** Analytics and forecast requests send
  `tz=<browser zone>`, so "today" and each day on a chart match the user's
  calendar.
- **Calendar dates.** The API returns days as `YYYY-MM-DD`.
  `parseCalendarDate` reads them as local midnight of that day.
  `new Date("2026-12-07")` would be read as UTC and show as 6 December
  anywhere west of Greenwich.
- **Forecast.** History now ends yesterday and today is reported
  separately, as the backend specifies. The chart draws actual completions
  through today and starts the dashed prediction line from today's value,
  as approved in M2.3. The explanation text states that today is excluded.

## Loading, error and empty states

| State | Statistics cards | Charts, tables, lists |
| --- | --- | --- |
| Loading | Tabler placeholder bar | Spinner with a label, at the content's height |
| Error | Alert above the cards, with "Try again" | Message, reason and "Try again" in the card |
| Empty | `0`, and `—` for a missing average | "No tasks yet.", "No tasks match…", "Not enough history to forecast" |

Each card on the Overview loads independently, so one slow or failed
request does not blank the page. If a background refresh fails while older
data is on screen, the older data stays.

## Tests

**Unit and component tests** (Vitest, Testing Library, jsdom): 174 tests in
`frontend/src/**/*.test.ts(x)`. They cover the API client, token storage,
the auth service against a stubbed backend, error messages, validation, the
API mapping for tasks, analytics and forecast, seconds handling, calendar
dates, route protection, session ending, and each data page's loading,
data, empty and error states.

```powershell
cd frontend
npm test
```

**Browser integration tests** (Playwright, Chromium): 18 tests in
`frontend/e2e/`. A real browser against the real stack: Nginx, FastAPI,
PostgreSQL and Redis. They run against an isolated stack
(`compose.e2e.yaml`, project `worklog-e2e`, in-memory database, port 8081),
never the development one, and every test creates its own throwaway
account.

```powershell
docker compose --env-file .env.test -f compose.e2e.yaml up --build --detach
cd frontend
npx playwright install chromium     # first time only
npm run test:e2e
cd ..
docker compose --env-file .env.test -f compose.e2e.yaml down --volumes
```

In that stack the per-IP login limit is raised to 1000, because every
browser test comes from one address and several fail a login on purpose.
The per-account limit keeps its real value, and one test exercises it.

## Known limitations

- **A session lasts at most 30 minutes.** There is no refresh token, so
  the user is asked to sign in again; unsaved text in an open form is lost
  at that moment.
- **Signing out is local.** The token remains valid on the server until it
  expires.
- **The token is readable by scripts** (see above).
- **Two tabs have separate sessions.** `sessionStorage` is per tab.
- **Data refreshes on navigation and focus, not live.** A change made in
  another tab or device appears the next time a page is opened or the tab
  regains focus.
- **No optimistic updates.** A change appears after the server confirms
  it, which is a short wait but never shows something that did not happen.
- **The bundle is one large file.** Not split or lazy-loaded yet.
