# Worklog — frontend

React + TypeScript single-page application for Worklog, built with Vite and
styled with Tabler UI (Bootstrap 5).

Current state: **M2.3 — Analytics and Forecast pages.** Application shell
plus working Overview, Tasks, Analytics and Forecast pages, all on shared
temporary in-memory sample data. Settings is still an empty container. No
backend calls or authentication yet.

## Requirements

- Node.js 22.22 or newer (required by React Router 8; Vite 8 needs 20.19+ / 22.12+)
- npm 10 or newer

## Commands (PowerShell, from this directory)

```powershell
npm install        # install dependencies
npm run dev        # development server, http://localhost:5173
npm run lint       # oxlint
npm run build      # type-check (tsc -b) and production build into dist\
npm run preview    # serve the production build locally
```

## Dependencies

Runtime

| Package | Purpose |
| --- | --- |
| `react`, `react-dom` | UI library |
| `react-router` | Client-side routing (v7+ ships as one package; `react-router-dom` is no longer needed) |
| `@tabler/core` | Official Tabler UI: compiled CSS (includes Bootstrap 5) and JS plugins |
| `@tabler/icons-react` | Official Tabler icons as React components (outline set) |
| `apexcharts` | Chart library used by Tabler's chart components. Pinned to 7.0.0, the version Tabler 1.8.1 is built against |
| `react-apexcharts` | Official React wrapper for ApexCharts |

**Licence note.** The direct dependencies are MIT-licensed (TypeScript is
Apache-2.0), except `apexcharts` and `react-apexcharts`, which use ApexCharts' own dual licence: a free Community
licence for individuals, education and organisations under USD 2M annual
revenue, and a paid commercial licence above that. See
https://apexcharts.com/license/ before reusing this code elsewhere.

Development (all from the official Vite `react-ts` template)

| Package | Purpose |
| --- | --- |
| `vite`, `@vitejs/plugin-react` | Dev server and bundler |
| `typescript`, `@types/*` | Type checking |
| `oxlint` | Linter shipped with the current Vite template |

## Directory structure

```
frontend/
├── index.html                 HTML entry; sets Tabler's combined layout mode
├── package.json
├── vite.config.ts
├── tsconfig*.json             Vite template defaults, unchanged
├── .oxlintrc.json             Vite template default, unchanged
└── src/
    ├── main.tsx               Entry: loads Tabler CSS, theme overrides, router
    ├── app/
    │   ├── router.tsx         Route table
    │   └── navigation.ts      Sidebar entries (path, label, icon)
    ├── layouts/
    │   └── AppLayout.tsx      Shell: sidebar + header + routed page
    ├── components/
    │   ├── layout/
    │   │   ├── Sidebar.tsx    Light vertical sidebar, responsive menu
    │   │   ├── Header.tsx     Top header (lg and up)
    │   │   ├── PageHeader.tsx Page title, optional action buttons, tab title
    │   │   └── PageBody.tsx   Page body container
    │   └── ui/                Reusable, feature-independent components
    │       ├── Modal.tsx      React wrapper around Tabler's modal plugin
    │       ├── StatCard.tsx   Statistics card (label above a large value)
    │       └── Pagination.tsx Tabler pagination control
    ├── features/
    │   ├── analytics/
    │   │   ├── taskStats.ts   Pure statistics functions (summary, counts by
    │   │   │                  status and priority, completions per day,
    │   │   │                  date ranges, duration format)
    │   │   ├── dateRanges.ts  Reporting periods offered: 7, 30, 90 days
    │   │   ├── chartTheme.ts  Chart colours
    │   │   └── components/
    │   │       ├── CompletionHistoryChart.tsx  Completions-per-day bar chart
    │   │       ├── StatusDonutChart.tsx        Tasks-by-status donut chart
    │   │       ├── PriorityBreakdown.tsx       Tabler progress bars
    │   │       └── DateRangeSelector.tsx       Tabler segmented control
    │   ├── forecast/
    │   │   ├── forecast.ts    Pure forecasting logic (replaced by API in M4)
    │   │   └── components/
    │   │       ├── ForecastChart.tsx  Actual vs predicted line chart
    │   │       └── ForecastTable.tsx  Daily predictions
    │   ├── overview/
    │   │   └── components/
    │   │       └── RecentTasksTable.tsx        Latest tasks, read-only
    │   └── tasks/
    │       ├── tasksContext.ts   Shared task state: context and useTasks()
    │       ├── TasksProvider.tsx Holds the records; create, update, delete
    │       ├── types.ts       Task, TaskStatus, TaskPriority, TaskFormValues
    │       ├── taskOptions.ts Labels, ordering and status dot classes
    │       ├── taskList.ts    Pure filter, sort and paginate functions
    │       ├── formatDate.ts  Date display format
    │       ├── sampleTasks.ts Temporary sample data (removed in M4)
    │       └── components/
    │           ├── TaskToolbar.tsx      Search and filter controls
    │           ├── TaskTable.tsx        Sortable table with actions dropdown
    │           ├── TaskStatusLabel.tsx  Status text with its coloured dot
    │           ├── TaskFormModal.tsx    Create and edit form
    │           └── DeleteTaskModal.tsx  Delete confirmation
    ├── pages/                 One component per route
    │   ├── OverviewPage.tsx
    │   ├── TasksPage.tsx
    │   ├── AnalyticsPage.tsx
    │   ├── ForecastPage.tsx
    │   ├── SettingsPage.tsx
    │   └── NotFoundPage.tsx
    └── styles/
        └── theme.css          The only custom CSS: primary colour override
```

## Routes

| Path | Page |
| --- | --- |
| `/` | Overview |
| `/tasks` | Tasks |
| `/analytics` | Analytics |
| `/forecast` | Forecast |
| `/settings` | Settings |
| anything else | Page not found |

Login and Registration will be added as routes outside `AppLayout`.

## Implementation notes

- **Tabler layout mode.** With a sidebar and a top header both inside `.page`,
  Tabler 1.8 hides the sidebar unless `<html>` carries
  `data-bs-navbar-position="combined"`. That attribute is set in `index.html`.
- **Primary colour.** Tabler 1.x defaults to `#066FD1`. `styles/theme.css`
  sets the approved `#206BC4` through Tabler's CSS variables.
- **Active sidebar entry.** Tabler styles `.nav-item.active` on the `<li>`,
  so `Sidebar.tsx` computes the route match itself with `useMatch`.
- **Mobile menu.** The sidebar collapse is toggled with React state, not
  Bootstrap's collapse plugin, so it closes when a link is followed. The
  trade-off is no slide animation.
- **Tabler JavaScript.** Loaded once in `main.tsx` (`import '@tabler/core'`).
  It powers the actions dropdowns through `data-bs-toggle` and the modals
  through `components/ui/Modal.tsx`, which drives Tabler's own Modal plugin so
  the animation, backdrop, focus trap and Escape key are Tabler's, not
  re-implemented.
- **Task state.** `TasksProvider` (mounted in `AppLayout`) holds the task
  records in React state, seeded from `sampleTasks.ts`, and shares them
  through React context. Pages read and change them with `useTasks()`.
  Changes are lost on reload by design. Filtering, sorting and pagination
  are pure functions in `taskList.ts`.
- **Dashboard statistics.** Everything on the Overview page is computed from
  the shared task records by the pure functions in `analytics/taskStats.ts`;
  nothing is hardcoded. "Pending" means every task that is not Done.
  "Average completion time" is the mean of completion date minus creation
  date over Done tasks. Days are bucketed in the browser's local time zone.
- **Charts.** ApexCharts through `react-apexcharts/core`, registering only
  the bar, donut and line chart types and the legend and annotations
  features. Tabler's
  `tabler-vendors.min.css` supplies the chart styling (gridlines, axis text,
  tooltips). `vite.config.ts` dedupes `apexcharts` as the wrapper recommends.
- **Analytics date ranges.** "Last N days" is today plus the N - 1 days
  before it, as whole calendar days in the browser's time zone
  (`lastDaysRange` in `taskStats.ts`). The completions chart counts tasks by
  completion date. Task distribution and priority breakdown cover tasks
  *created* in the range, counted by their current status and priority.
- **Forecast.** `features/forecast/forecast.ts` is pure and UI-independent:
  `forecastCompletions(tasks, today)` returns a `ForecastResult`, and the
  Forecast page depends only on that shape, so M4 can swap in the backend.
  History is the days up to and including today, at most 56, starting no
  earlier than the first task's creation day; zero-completion days count as
  zeros. With 14 or more days of history each of the next 7 days (starting
  tomorrow) is the mean for that weekday; with 7 to 13 days every day is the
  overall daily mean; with fewer than 7 no forecast is shown.
- **Chart hover.** Every x-axis chart uses a shared tooltip with
  `intersect: false` and the same crosshair (`xAxisCrosshairs` in
  `chartTheme.ts`), so hovering anywhere in a day's column shows the line
  and the tooltip, including days with zero completions. In the forecast
  chart `markers.size` must stay a uniform 0: with per-series sizes
  ApexCharts positions the crosshair from static marker elements, which
  breaks tracking wherever a series has no points.
- **Empty data.** With no tasks the cards show 0 and "—", and each chart is
  replaced by a short message instead of an empty plot.
- **Automatic dates.** `createdAt` is set on creation. `completedAt` is set
  when a task's status becomes Done and cleared when it leaves Done.
- **Typography.** Tabler's default system font stack is used; no web font is
  loaded.
