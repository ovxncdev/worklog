# Worklog — frontend

React + TypeScript single-page application for Worklog, built with Vite and
styled with Tabler UI (Bootstrap 5).

Current state: **M4 — integrated with the backend.** Every page runs on the
API: sign-in and registration, tasks, statistics, analytics and the
forecast. There is no mock data or mock authentication left. The
integration design is documented in
[../docs/frontend-integration.md](../docs/frontend-integration.md).

## Requirements

- Node.js 22.22 or newer
- npm 10 or newer
- A running backend. `docker compose up` in the project root provides one
  on port 8000, which the development server proxies to.

## Commands (PowerShell, from this directory)

```powershell
npm install        # install dependencies
npm run dev        # dev server with hot reload, http://localhost:5173
npm run lint       # oxlint
npm test           # unit and component tests (Vitest)
npm run build      # type-check (tsc -b) and production build into dist\
npm run preview    # serve the production build locally
npm run test:e2e   # browser tests (Playwright); see below
```

`npm run dev` and `npm run preview` forward `/api` to
`http://127.0.0.1:8000`. Set `VITE_API_PROXY_TARGET` to point elsewhere.

Browser tests need the isolated end-to-end stack running and, once,
`npx playwright install chromium`. See the root README.

## Dependencies

Runtime

| Package | Purpose |
| --- | --- |
| `react`, `react-dom` | UI library |
| `react-router` | Client-side routing |
| `@tanstack/react-query` | Server-state cache: fetching, loading and error states, invalidation |
| `@tabler/core` | Official Tabler UI: compiled CSS (includes Bootstrap 5) and JS plugins |
| `@tabler/icons-react` | Official Tabler icons as React components (outline set) |
| `apexcharts`, `react-apexcharts` | Charts, as used by Tabler. Pinned to the version Tabler 1.8.1 is built against |

Development

| Package | Purpose |
| --- | --- |
| `vite`, `@vitejs/plugin-react` | Dev server and bundler |
| `typescript`, `@types/*` | Type checking |
| `oxlint` | Linter |
| `vitest`, `jsdom` | Unit test runner and browser-like environment |
| `@testing-library/react`, `/user-event`, `/jest-dom` | Component tests through the rendered page |
| `@playwright/test` | Browser integration tests |

**Licence note.** The direct dependencies are MIT-licensed (TypeScript and
Playwright are Apache-2.0), except `apexcharts` and `react-apexcharts`,
which use ApexCharts' own dual licence: a free Community licence for
individuals, education and organisations under USD 2M annual revenue, and
a paid commercial licence above that. See https://apexcharts.com/license/.

## Directory structure

```
frontend/
├── index.html                 HTML entry; sets Tabler's combined layout mode
├── vite.config.ts             Build, /api dev proxy, Vitest configuration
├── playwright.config.ts       Browser test configuration
├── Dockerfile, nginx/         Production image: Nginx serving dist + /api proxy
├── e2e/                       Browser integration tests (Playwright)
└── src/
    ├── main.tsx               Entry: styles, query client, auth service, router
    ├── app/
    │   ├── router.tsx         Route table and guards
    │   └── navigation.ts      Sidebar entries
    ├── lib/                   Feature-independent plumbing
    │   ├── api/client.ts      The only caller of fetch: token, errors, 401s
    │   ├── api/errorMessage.ts  User-facing text for any API error
    │   ├── queryClient.ts     Query defaults, cache keys, invalidation
    │   ├── dates.ts           Calendar dates from the API; browser time zone
    │   └── useDebouncedValue.ts
    ├── layouts/               AppLayout (shell), AuthLayout (centred)
    ├── components/
    │   ├── layout/            Sidebar, Header, PageHeader, PageBody
    │   └── ui/                Modal, Pagination, StatCard, LoadingState,
    │                          ErrorState, QueryContent
    ├── features/
    │   ├── auth/              authService (contract), apiAuthService,
    │   │                      tokenStorage, AuthProvider, route guards,
    │   │                      validation, messages, form fields
    │   ├── tasks/             tasksApi, taskQueries, types, table, toolbar,
    │   │                      form and delete modals
    │   ├── analytics/         analyticsApi, analyticsQueries, charts,
    │   │                      priority bars, range selector, duration format
    │   ├── forecast/          forecastApi, forecastQueries, chart, table
    │   └── overview/          Recent tasks table
    ├── pages/                 One component per route
    ├── styles/theme.css       The only custom CSS: primary colour override
    └── test/                  Test helpers: fetch stub, app renderer
```

Unit tests sit next to the code they test as `*.test.ts` or `*.test.tsx`.

## Routes

| Path | Page | Access |
| --- | --- | --- |
| `/login` | Login | Signed out only |
| `/register` | Registration | Signed out only |
| `/` | Overview | Signed in |
| `/tasks` | Tasks | Signed in |
| `/analytics` | Analytics | Signed in |
| `/forecast` | Forecast | Signed in |
| `/settings` | Settings | Signed in |
| anything else | Page not found | Signed in |

Signed-out visitors to a protected path are sent to `/login` and returned
to that path after signing in. Signed-in visitors to `/login` or
`/register` are sent to Overview.

## Implementation notes

- **Data flow.** Pages use query hooks, hooks call per-endpoint API
  functions, and those call the API client. Only the API functions know
  the API's field names; only the client knows about `fetch` and tokens.
- **Server state** lives in the TanStack Query cache. Any task change
  invalidates task lists, statistics, analytics and the forecast, so they
  are refetched rather than patched.
- **Session.** The access token is kept in `sessionStorage`. The session
  ends on sign-out, at the token's expiry time, or when the server rejects
  the token, and each of those clears the token and the whole cache.
- **No calculations.** Statistics, analytics and the forecast are computed
  by the backend. The frontend formats and displays them.
- **Units.** Durations from the API are in seconds
  (`formatDurationSeconds`). Calendar dates from the API are parsed with
  `parseCalendarDate`, never `new Date(string)`.
- **Tabler layout mode.** With a sidebar and a top header both inside
  `.page`, Tabler 1.8 hides the sidebar unless `<html>` carries
  `data-bs-navbar-position="combined"`, set in `index.html`.
- **Primary colour.** Tabler 1.x defaults to `#066FD1`. `styles/theme.css`
  sets the approved `#206BC4` through Tabler's CSS variables.
- **Tabler JavaScript** is loaded once in `main.tsx`. It powers the actions
  dropdowns and, through `components/ui/Modal.tsx`, the modals.
- **Modal timing.** Tabler ignores a request to hide a modal while its
  0.3-second opening animation is running. `components/ui/Modal.tsx`
  remembers such a request and carries it out when the animation ends;
  otherwise a save that finishes very quickly leaves the dialog open.
- **Chart hover.** Every x-axis chart uses a shared tooltip and the same
  crosshair (`xAxisCrosshairs` in `chartTheme.ts`). In the forecast chart
  `markers.size` must stay a uniform 0, or the crosshair stops tracking
  wherever a series has no points.
