# Performance and accuracy report

The measured outcome of the two M5 evaluations: how much faster the
forecast endpoint became, and how accurate the forecast is against a
simple baseline.

**Where these numbers come from.** Both evaluations were run on the
project owner's machine (Windows, Docker Desktop with WSL2) on 8 December
2026, and the figures below are the ones reported from that run. The full
output of the same run, with every table, the machine description, the
dataset fingerprint and the query plans, is written by the tools
themselves to:

- [results/forecast-performance.md](results/forecast-performance.md) and `.json`
- [results/forecast-accuracy.md](results/forecast-accuracy.md) and `.json`

Those generated files are the record. This page quotes only the headline
figures and explains how to read them. If a number here ever disagrees
with the generated files, the generated files are right. Nothing on this
page was measured anywhere else or estimated.

## Performance: `GET /api/forecast`

**Change.** Daily completion counting moved from Python (load every task
row of the user, count in application code) to PostgreSQL (one grouped
query), supported by a new index on `(owner_id, completed_at)`.
Method: [forecast-performance.md](forecast-performance.md).

**Setup.** One synthetic dataset, loaded once: **239,680 tasks across 203
users**. Four configurations measured on identical data, with identical
requests, warm-up and sample sizes.

**Result, large user (about 45,000 tasks).**

| | Median response time |
| --- | ---: |
| Before: Python aggregation, no index | 159.10 ms |
| After: SQL aggregation with the index | 4.30 ms |
| Speed-up | about 37x |

**Correctness.** All four configurations returned **identical responses**
for every measured user and time zone. The optimisation changed how the
counts are obtained, not what the forecast says.

The p95 times, the two smaller users, the separate contributions of SQL
aggregation and of the index, and the control configuration are in the
generated results file.

**How to read it.**

- The 37x applies to the largest user, a stress case of roughly 45,000
  tasks. The baseline's cost grows with the number of tasks a user owns,
  so the gain is smaller for smaller users, and for a user with a few
  hundred tasks most of the response time is fixed overhead (HTTP, token
  verification, loading the user) that neither change touches.
- These are single-request latencies on one machine with a warm cache and
  no concurrent load. They are comparable with each other, not with
  another machine or a production deployment.
- No cache is involved in any configuration.

## Accuracy: weekday-average forecast

**Question.** On days it has not seen, is the forecast closer to what
happened than a simple moving average?
Method: [forecast-accuracy.md](forecast-accuracy.md).

**Setup.** Chronological holdout (the last 90 days of each series),
rolling origin, seven-day forecasts, no information from the target days.
Synthetic histories of 125 users in five behaviour groups. Days with zero
completions are included.

**Result, all users.**

| Method | Mean absolute error (tasks per day) |
| --- | ---: |
| Weekday average (the forecast) | 1.276 |
| Seven-day moving average (baseline) | 1.786 |
| Difference | about 28.6% lower |

The breakdown by kind of user, by days ahead, for zero and non-zero days,
and the 56-day control are in the generated results file.

**How to read it.**

- **This is a result on synthetic data.** Most of the generated users
  complete tasks in a weekly rhythm, which is exactly what a
  weekday-average forecast assumes. The result shows the method works when
  that assumption holds. It is not evidence about real users.
- The overall figure averages five equally weighted groups. The per-group
  table in the generated file is more informative than the total: check
  the group without a weekly pattern and the group with a growth trend
  before drawing conclusions.
- No statistical significance is claimed. The predictions overlap heavily
  and are not independent.
- The API still returns no confidence or accuracy figure with a forecast.

## Reproducing

```powershell
docker compose --env-file .env.test -f compose.bench.yaml run --rm --build bench
docker compose --env-file .env.test -f compose.bench.yaml run --rm accuracy
docker compose --env-file .env.test -f compose.bench.yaml down --volumes
```

The accuracy figures are deterministic: the same seed gives the same
numbers on any machine. The timing figures are not; the dataset and the
procedure are.
