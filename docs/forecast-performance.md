# Forecast performance

What was changed to make `GET /api/forecast` faster, how the effect is
measured, and how to repeat the measurement.

**Measured results are not in this file.** The benchmark writes them to
[results/forecast-performance.md](results/forecast-performance.md) when it
is run. That file contains only numbers produced on the machine that ran
it. If it does not exist, the benchmark has not been run yet.

## The problem

Until M5 the forecast loaded every task the user had ever created (four
columns per row) and counted completions per day in Python. The forecast
only looks at the last eight weeks, but the cost grew with the user's whole
history: more rows read by PostgreSQL, sent over the connection, turned
into Python objects, and looped over twice.

## The two changes

### 1. Count in PostgreSQL

The forecast needs two facts. Each is now one query.

```sql
-- When did this user start? (limits history for new users)
SELECT min(created_at) FROM tasks WHERE owner_id = :owner;

-- Completions in each day of the window
SELECT width_bucket(completed_at, :day_boundaries), count(*)
FROM tasks
WHERE owner_id = :owner
  AND completed_at >= :first_boundary
  AND completed_at <  :last_boundary
GROUP BY 1;
```

At most 57 small rows come back, however many tasks the user has. The
forecasting method itself is untouched: the same function turns daily
counts into predictions whichever way the counts were obtained.

**Time zones stay in one place.** A "day" depends on the user's time zone.
Rather than have PostgreSQL convert each timestamp
(`completed_at AT TIME ZONE ...`), the application computes the instant
each local day starts (`worklog.core.dates.day_boundaries`) and passes
those instants as an array. `width_bucket` only compares instants. This
means:

- the SQL and Python paths use the same time zone rules, from the same
  `tzdata` package, so they cannot drift apart;
- the range condition is a plain comparison on `completed_at`, which an
  index can serve;
- a zone name known to Python but not to PostgreSQL cannot cause an error.

### 2. An index on `(owner_id, completed_at)`

Migration `c41d7e9a2b60`. With it, PostgreSQL can read exactly one user's
completions inside the window from the index alone. Without it, the query
above still has to visit every task the user owns to find the recent ones.

The first query was already served by the existing
`(owner_id, created_at)` index.

### What was not changed

- **The original implementation is kept.** Setting
  `WORKLOG_FORECAST_AGGREGATION=python` selects it. It is the "before" in
  the benchmark and the reference the SQL path is tested against. The
  default is `sql`.
- **No cache.** Not in Redis (which is still used only for login rate
  limiting), not in the process, not in HTTP headers. Every request in
  every configuration runs its queries again.
- **`/api/stats` and `/api/analytics`** still aggregate in Python. This
  milestone was scoped to the forecast.

## What is measured

`GET /api/forecast?tz=America/Toronto`, over HTTP, in four configurations:

| Configuration | Aggregation | Index | Purpose |
| --- | --- | --- | --- |
| Python, no index | `python` | no | The M4 state: the baseline |
| SQL, no index | `sql` | no | Effect of SQL aggregation alone |
| SQL + index | `sql` | yes | The M5 state |
| Python + index | `python` | yes | Control: the index should not matter here |

"SQL, no index" against "SQL + index" is the index's additional effect.

For three users of different sizes, because the baseline's cost depends on
how many tasks a user has:

| User | Tasks (approx.) | Stands for |
| --- | ---: | --- |
| `small` | 500 | A year of light personal use |
| `medium` | 4,700 | Two years of heavy personal use |
| `large` | 45,000 | A shared or automated account: the stress case |

Reported per configuration and user: **median** and **p95** response time
in milliseconds (also mean, minimum and maximum in the JSON file). p95 is
the nearest-rank percentile: an actually measured request, not an
interpolation.

## Keeping the comparison fair

Everything except the aggregation setting and the index is identical
across configurations.

- **Same data.** One dataset is generated and loaded once. Switching the
  index on and off is done by the Alembic migration itself (`upgrade` /
  `downgrade` by one revision); rows are never reloaded. The dataset's
  SHA-256 fingerprint is printed and stored with the results.
- **Same "now".** The benchmark server's clock is pinned to the instant
  the dataset was generated for (1 December 2026, 17:00 UTC), so the
  eight-week window always contains the same days. The pin uses FastAPI's
  dependency override in `benchmarks/server.py`; production code has no
  such switch.
- **Same requests.** Same URL, same user, same time zone, one request at a
  time on one keep-alive connection, with a real signed token.
- **Same warm-up.** 20 requests are sent and discarded before timing
  starts, in every configuration, so connection set-up, Python imports and
  PostgreSQL's buffer cache are warm for all of them.
- **Same sample size.** 100 timed requests per round, three rounds, so 300
  per configuration and user. The rounds interleave the configurations
  (A B C D, A B C D, A B C D), so a slow or busy period on the machine
  does not fall on one configuration only.
- **Same planner state.** `VACUUM (ANALYZE)` runs after loading and after
  every index change, so statistics are fresh and index-only scans are
  possible in every configuration that could use one.
- **A fresh server process** per configuration, so no state carries over.
- **Equivalence is checked first.** Each configuration's JSON responses
  for all three users in five time zones are compared with the baseline's.
  If any differ, the benchmark exits with an error and writes no results.

`EXPLAIN (ANALYZE, BUFFERS)` of the counting query, with and without the
index, is saved with the results to show what PostgreSQL actually did.

## The dataset

Generated by `backend/benchmarks/dataset.py` from a fixed seed
(`20261207`): 203 users and about 240,000 tasks. Three users are measured;
200 "background" users give the table and its indexes realistic bulk.

For each user and day, the number of new tasks is Poisson-distributed
around the user's daily rate, scaled by a weekday pattern (quiet weekends
for most) and, for some, slow growth. Tasks are created during working
hours in the user's time zone. Most are completed after a log-normal delay
(median 20 hours), and completions that land on a quiet day tend to slip
to the next one. The rest stay open.

The data is reproducible: each user has their own seeded generator, and
nothing depends on the clock or the database. A unit test pins the
generator's output.

## Running it

From the project root, in PowerShell. Takes several minutes.

```powershell
docker compose --env-file .env.test -f compose.bench.yaml run --rm --build bench
docker compose --env-file .env.test -f compose.bench.yaml down --volumes
```

Results appear on screen and in `docs\results\forecast-performance.md` and
`.json`.

Options, after `bench` (repeat the module name when passing any):

```powershell
docker compose --env-file .env.test -f compose.bench.yaml run --rm bench `
    python -m benchmarks.forecast_performance --rounds 5 --requests 200
```

| Option | Default | Meaning |
| --- | ---: | --- |
| `--rounds` | 3 | Times the four configurations are cycled through |
| `--requests` | 100 | Timed requests per round, configuration and user |
| `--warmup` | 20 | Discarded requests before each timed block |
| `--seed` | 20261207 | Dataset seed |
| `--background-users` | 200 | Users other than the three measured ones |

The benchmark runs in its own Compose project (`worklog-bench`) with its
own database, `worklog_bench`. Before it migrates, truncates or loads
anything, it asks PostgreSQL which database the connection is on and stops
unless the answer is exactly `worklog_bench`.

## Reading the results

- Every request also pays for things neither change touches: HTTP parsing,
  verifying the token, loading the user row, building the response. That
  fixed cost is a floor under every number. For a small user it is most of
  the response time, so expect little or no difference there.
- The gap between the baseline and the SQL configurations should widen as
  the user gets larger, because only the baseline's cost depends on the
  total number of tasks.
- The index's own effect is the difference between the two SQL rows. It
  can be small in absolute terms, because the query is already fast
  without it at these sizes.
- "Python + index" should be close to "Python, no index". If it is not,
  something other than the changes is influencing the run.

## Limitations

- **One machine, one moment.** The numbers depend on the CPU, on Docker's
  virtualisation (WSL2 on Windows), and on what else is running. Compare
  configurations within one run, not numbers across machines.
- **Client and server share the container.** The benchmark client, the
  API process and (in another container) PostgreSQL compete for the same
  CPUs. There is no network latency, so real-world times would be higher
  for every configuration by about the same amount.
- **No concurrency.** One request at a time. This measures latency, not
  throughput, and does not show behaviour under load or lock contention.
- **Warm cache only.** The data fits in memory and is warmed up. The first
  request after a restart, or a database much larger than memory, is not
  represented.
- **Synthetic data.** Row sizes and distributions are plausible, not real.
- **p95 from 300 samples** rests on the 15 slowest requests and moves
  between runs more than the median does.
- **The index is not free.** It takes disk space and makes every insert
  and every change of `completed_at` slightly slower. That cost is not
  measured here.
- **Run once, results differ.** Timing is not reproducible to the
  millisecond; the dataset and the procedure are.
