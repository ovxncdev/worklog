# Statistics, analytics and forecasting

Three read-only endpoints that summarise the signed-in user's tasks. This
document records what each figure means, the assumptions behind it and
what the forecast can and cannot tell you.

Code: `backend/src/worklog/modules/analytics/`,
`backend/src/worklog/modules/forecasting/` and
`backend/src/worklog/core/dates.py`.

All three require `Authorization: Bearer <token>` and only ever read the
caller's own tasks.

## Time zones

A count is the same everywhere; a *day* is not. 03:30 UTC on 7 December is
still 6 December in Toronto. So every day-based figure is computed in one
explicit time zone.

- `GET /api/analytics` and `GET /api/forecast` take a `tz` query parameter:
  an IANA zone name such as `America/Toronto`. The frontend should send the
  browser's zone
  (`Intl.DateTimeFormat().resolvedOptions().timeZone`), so days match what
  the user sees.
- The default is `UTC`. An unknown name is a `422`.
- The response echoes the zone in `timezone`, and all dates in it are
  calendar dates in that zone (`YYYY-MM-DD`, no time, no offset).
- "Today" is the current date in that zone, from the server's clock.
- Timestamps are stored as absolute instants (`timestamptz`) and converted
  to the requested zone only when grouping into days.
- Days are handled as calendar dates, never as 24-hour spans, so the
  23-hour and 25-hour days around clock changes need no special handling
  and are tested.
- `GET /api/stats` takes no time zone: totals and a duration do not depend
  on one.

The server does not store a time zone per user. Two devices in different
zones will legitimately see the same completion on different days.

## GET /api/stats

Totals over all of the user's tasks, with no date window.

```json
{
  "total_tasks": 24,
  "completed_tasks": 13,
  "pending_tasks": 11,
  "average_completion_seconds": 285120.0,
  "status_distribution": [
    { "status": "todo", "count": 7 },
    { "status": "in-progress", "count": 4 },
    { "status": "done", "count": 13 }
  ]
}
```

| Field | Definition |
| --- | --- |
| `total_tasks` | Every task the user owns |
| `completed_tasks` | Tasks whose status is `done` |
| `pending_tasks` | Every task that is not done: `todo` plus `in-progress` |
| `average_completion_seconds` | Mean of `completed_at - created_at` over completed tasks. `null` when none are completed |
| `status_distribution` | All tasks by current status, in workflow order, zeros included |

- The average is a mean, so one task left open for months and then closed
  moves it a lot. No median is reported.
- It measures creation to completion, not time actually spent working.
- A task that is reopened stops counting as completed; completing it again
  counts from its original creation time.
- `status_distribution` was not in the four requested statistics. It is
  included because the approved Overview page shows a donut of all tasks
  by status, which the other fields cannot provide (they do not separate
  `todo` from `in-progress`).

## GET /api/analytics

Query: `days` = `7`, `30` (default) or `90`; `tz` (default `UTC`). Any other
`days` value is a `422`.

```json
{
  "timezone": "America/Toronto",
  "days": 7,
  "start_date": "2026-12-01",
  "end_date": "2026-12-07",
  "completions": [ { "date": "2026-12-01", "count": 1 }, "… one per day …" ],
  "completed_count": 1,
  "created_count": 6,
  "status_distribution": [ { "status": "todo", "count": 6 }, "…" ],
  "priority_distribution": [ { "priority": "high", "count": 2, "percent": 33.3 }, "…" ]
}
```

- **The window.** "Last N days" is today plus the N - 1 days before it, as
  whole calendar days in `tz`. It always ends today.
- **`completions`** counts tasks by the date they were completed. It always
  has exactly `days` entries, oldest first, with zero days present.
- **The two distributions** cover tasks *created* in the window, counted by
  their *current* status and priority. `created_count` is their basis.
  A task created before the window but completed inside it appears in
  `completions` and not in the distributions.
- **`priority_distribution`** is ordered high, medium, low. `percent` is
  the share of `created_count`, 0 to 100, and 0 for every priority when
  nothing was created.
- These are the same definitions as the approved Analytics page.
- Figures describe the current state of the data. If a task is reopened or
  deleted, past days change accordingly; no history of changes is kept.

## GET /api/forecast

Query: `tz` (default `UTC`).

```json
{
  "timezone": "America/Toronto",
  "method": "weekday_average",
  "history_days": 35,
  "min_history_days": 7,
  "max_history_days": 56,
  "history": [ { "date": "2026-11-02", "count": 0 }, "… ending yesterday …" ],
  "today": { "date": "2026-12-07", "count": 1 },
  "predictions": [
    { "date": "2026-12-08", "weekday": "Tuesday", "predicted": 0.8 },
    "… seven days …"
  ],
  "predicted_total": 2.2,
  "daily_average": 0.314
}
```

### Method

1. **Training history** is complete calendar days only: it ends
   *yesterday*. It reaches back at most 56 days and never before the day
   the user's first task was created.
2. **Zero days count.** Each day in that range is one observation, whether
   or not anything was completed.
3. **Weekday average** (`method: weekday_average`). When every weekday has
   at least two observations, each future day is the mean number of
   completions on that weekday. Because history is a run of consecutive
   days, this happens exactly when there are 14 or more days of history.
4. **Fallback** (`method: overall_average`). With 7 to 13 days of history,
   every future day is the overall mean completions per day.
5. **Insufficient history** (`method: insufficient_history`). With fewer
   than 7 days, no forecast is made: `predictions` is empty and
   `predicted_total` and `daily_average` are `null`, not zero.

`predictions` covers the seven days starting tomorrow. `predicted_total` is
their sum and `daily_average` their mean.

### Why today is excluded

Today is not over. Counting its completions so far as a full day would
understate that weekday's average, by more the earlier in the day you ask.
`today` is returned separately so the page can still show it, and it joins
`history` automatically once the day has ended.

This differs from the temporary browser-side forecast in the frontend
(M2.3), which included today. The backend rule replaces it at integration.

### Assumptions

- **The future resembles the recent past.** Next Tuesday is expected to
  look like the average recent Tuesday.
- **Weekday is the only pattern.** No trend, no seasonality beyond the
  week, no holidays, no awareness of how many tasks are currently open.
- **Each day counts equally.** A completion eight weeks ago weighs the same
  as one last week.
- **Use started with the first task.** Days before it are not treated as
  "zero completions".

### Limitations

- **No confidence or accuracy figure is given, because none is computed.**
  The method does not estimate its own error, and the API will not invent
  one. The numbers are averages, not guarantees.
- **Little data means a rough estimate.** With two weeks of history each
  weekday's average rests on two observations.
- **Predictions are averages, so usually not whole numbers.** `0.4` means
  "about two completions every five such days", not "0.4 of a task".
- **Slow to react.** A change in working pattern takes weeks to show.
- **Blind to backlog.** It can predict completions when there is nothing
  left to complete.
- **Evaluated on synthetic data only.** A holdout evaluation against a
  moving-average baseline exists ([forecast-accuracy.md](forecast-accuracy.md)),
  but it uses generated task histories. Whether the method beats a simpler
  one for a given real user is still unknown.
- **History follows the current data.** Reopening or deleting a completed
  task removes it from history and changes the forecast.

## Data isolation

The analytics and forecasting modules never query tasks themselves. They
go through `tasks.service` (`get_task_snapshots`, and for the forecast
`get_first_task_created_at` and `count_completions_by_day`), and every
query behind those functions has `WHERE tasks.owner_id = :authenticated_user`.
There is no code path that computes a figure across users, and each
endpoint has a test proving another user's tasks do not affect it.

## Performance

**Forecast (optimised in M5).** PostgreSQL counts the completions per day,
helped by an index on `(owner_id, completed_at)`; at most 57 rows reach the
application however many tasks the user has. The original implementation,
which loads every task row and counts in Python, is kept and can be
selected with `WORKLOG_FORECAST_AGGREGATION=python`. Both return the same
forecast, and tests compare them. What was changed, how it was measured
and how to repeat it: [forecast-performance.md](forecast-performance.md).

**Statistics and analytics (not optimised).** `/api/stats` and
`/api/analytics` still load every task row the user owns (four columns
each) and count in Python, so their response time and memory grow linearly
with the number of tasks. The same approach used for the forecast would
apply to them.

## For the frontend integration (M4)

| Frontend today (mock) | API |
| --- | --- |
| `averageCompletionMs` | `average_completion_seconds` (multiply by 1000) |
| Status value `in_progress` | `in-progress` |
| Days bucketed in the browser's zone | Send `tz` with the browser's zone |
| Forecast history includes today | `history` ends yesterday; `today` is separate |
| Overview donut: all tasks by status | `status_distribution` from `/api/stats` |
| Overview chart: 30 days of completions | `/api/analytics?days=30` |
