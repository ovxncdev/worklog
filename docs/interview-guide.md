# Interview preparation guide

Notes for presenting and defending Worklog. Every figure here is taken
from the project's own documents; where a result has limits, the limit is
stated with it, because an interviewer will ask.

## One-minute summary

> Worklog is a task manager with a small analytics layer: it shows how many
> tasks you complete per day and forecasts the next seven days. The
> frontend is React and TypeScript with Tabler; the backend is a FastAPI
> modular monolith on PostgreSQL. Redis is used for one thing, limiting
> failed sign-ins. Everything runs in Docker Compose. I measured two
> things rather than assume them: moving the forecast's aggregation into
> SQL with a supporting index cut the median response for a 45,000-task
> user from 159 ms to 4.3 ms with identical output, and on synthetic data
> the weekday-average forecast had about 29% lower error than a seven-day
> moving average. It is tested at three levels: 705 backend tests, 174
> frontend unit tests and 18 browser tests against the full stack.

## Numbers to know

| Figure | Value | The caveat that goes with it |
| --- | --- | --- |
| Forecast median latency, large user | 159.10 ms to 4.30 ms, about 37x | Stress-case user (about 45,000 tasks); one machine; warm cache; one request at a time |
| Benchmark dataset | 239,680 tasks, 203 users | Synthetic, seeded, fingerprinted |
| Responses before and after | Identical in all four configurations | Checked by the benchmark itself, and by tests |
| Forecast MAE | 1.276 against 1.786 for the 7-day moving average, about 28.6% lower | Synthetic data built with a weekly rhythm; not evidence about real users |
| Backend tests | 705 (300 unit, 405 integration) | |
| Frontend tests | 174 unit and component; 18 browser | Browser tests in Chromium only |
| Sign-in limits | 5 failures per account, 20 per IP, 15 minutes | Fixed window |
| Token lifetime | 30 minutes | No refresh token |
| Forecast window | 56 days of history, 7 days ahead | Needs 7 days for any forecast, 14 for the weekday method |

Have `docs/results/forecast-performance.md` and
`docs/results/forecast-accuracy.md` open: they hold the p95 figures and
the per-group breakdowns.

## Five-minute demo

1. **Register and sign in.** Point out: generic error on a wrong password;
   the sixth wrong attempt is refused with a wait time.
2. **Tasks.** Create, edit, mark done, delete. Search, filter, sort, page.
   Reload the page: it is all from PostgreSQL.
3. **Overview and Analytics.** Mark a task done and show the numbers move
   without a reload (cache invalidation). Switch 7 / 30 / 90 days.
4. **Forecast.** Explain the dashed line, the "How this is calculated"
   panel, and that no confidence figure is shown because none is computed.
5. **Isolation.** Sign out, sign in as a second user: nothing of the
   first user's is visible.
6. **Under the hood.** `/api/docs`; `docker compose ps`; then the
   performance and accuracy result files.

A new account has no history, so the forecast will say "not enough
history". Either demo with an account that has a few weeks of tasks, or
show that message deliberately: it is the honest behaviour.

## Architecture questions

**Why a modular monolith and not microservices?**
One developer, one database, four small modules. Services would add
network hops, deployment units and partial-failure handling for no
benefit at this size. The modules have real boundaries (analytics and
forecasting may only reach tasks through `tasks.service`), which is where
a split would go if scale ever required it.

**How is the backend layered?**
Router (HTTP) to service (rules, transactions) to repository (queries),
with Pydantic schemas at the edge and pure functions for the calculations.
The forecast and the statistics are functions of plain data: no database,
no HTTP, no clock. That is why they have fast unit tests and why the
accuracy evaluation can call the production forecast directly.

**Why synchronous SQLAlchemy in FastAPI?**
Simplicity. Sync endpoints run in FastAPI's thread pool. Async database
access would raise peak concurrency per process, at the cost of async
sessions everywhere and easier-to-make mistakes. For this workload the
bottleneck is not connection concurrency. I would revisit it with a load
test in hand.

**Why PostgreSQL as the only source of truth? Why not cache in Redis?**
One place where data lives means no invalidation bugs and no stale
dashboards. Redis holds only counters that are allowed to disappear. The
performance problem I had was solved by a better query and an index,
which is the first thing to try before adding a cache.

**Why same-origin through Nginx?**
No CORS, no API URL to configure per environment, and the backend is
never directly exposed to the browser.

**Why TanStack Query on the frontend?**
Server state (tasks, statistics) is not UI state. The library gives
caching, loading and error states and, importantly, invalidation: any task
change marks tasks, statistics, analytics and forecast as stale, so they
are refetched rather than patched by hand. On sign-out the whole cache is
cleared so the next user cannot see anything.

## Security questions

**How are passwords stored?**
Argon2id with a per-hash salt, library default parameters (64 MiB, 3
passes). Only the hash is stored, no response model has a password field,
and hashes are upgraded on login if parameters are raised later.

**Why JWT, and what are its weaknesses here?**
Stateless verification, no session store. Weaknesses I accept and
document: no revocation (a token is valid for its 30 minutes), no refresh
token, and one signing key. I do load the user on every request, so a
deactivated or deleted account is refused immediately.

**Where is the token kept, and is that safe?**
`sessionStorage`. It survives a reload and dies with the tab, but a
cross-site scripting bug could read it. An HttpOnly cookie would be safer
against that and would need CSRF protection and backend changes. I chose
the simpler option, wrote down the risk, and rely on React's escaping; a
Content-Security-Policy is the next hardening step and is not in place.

**How do you stop one user reading another's tasks?**
The user id comes only from the verified token. Every query on `tasks`
starts from `WHERE owner_id = :user`; another user's task id returns 404,
the same as a missing one, so it does not even confirm the task exists.
Request models reject unknown fields, so `owner_id` cannot be sent. There
are tests with two users for every endpoint, and a browser test that signs
in as a second user in the same tab.

**How does the rate limiter work, and what was wrong with the first version?**
Two fixed-window counters in Redis, per account (hashed email) and per
IP. The first version checked the counter, verified the password, then
recorded the failure. Password verification is deliberately slow, so
parallel requests all passed the check before any failure was written: a
burst could exceed the limit. Now one atomic Lua script checks both
counters and increments both before verification, and a correct password
takes its own attempt back. A test releases 40 threads at once and exactly
five get through.

**What happens if Redis is down?**
Sign-in fails closed with 503. Letting people in without a limiter would
remove brute-force protection exactly when nobody is watching. Existing
sessions and registration keep working.

**What did your security audit find?**
Three things, all fixed with regression tests: that race; a null
character in the login email causing a 500 instead of a 401; and database
errors logging their parameters. It was a self-audit, not an independent
one, and I say so in the report.

**Does the API reveal whether an email is registered?**
Login does not: same response and similar timing (a dummy hash is
verified for unknown addresses). Registration does, with a 409. Fixing
that needs email verification, which is out of scope and listed as a
limitation.

## Forecasting questions

**How does the forecast work?**
For each of the next seven days it predicts the mean number of
completions on that weekday over the last eight weeks. Today is excluded
because it is not over. With 7 to 13 days of history it falls back to the
overall daily mean, and below 7 days it says it cannot forecast.

**Why such a simple method?**
It matches the data: a few dozen daily counts per user with a weekly
rhythm. It is explainable in one sentence in the UI, has no parameters to
fit, and cannot overfit. A model needing training data per user would be
hard to justify for series this short.

**How do you know it is any good?**
I evaluated it with a chronological holdout: the last 90 days of each
series are test data, each forecast sees only the days before it, and I
compare mean absolute error with a seven-day moving average. Result:
1.276 against 1.786. Then the caveats, unprompted: the data is synthetic
and most of it has the weekly pattern the method assumes; I added users
with no weekly pattern and with a growth trend so the weaknesses show;
and I added a 56-day moving average as a control to separate "longer
window" from "knows the weekday".

**Why MAE?**
It is in the unit users care about (tasks per day) and is defined when
the actual value is zero, which is common here. Percentage errors are not.

**How did you avoid leakage?**
A method is a function of the days before "today" and receives nothing
else. Nothing is tuned on the test period. There is a test that rewrites
the future of a series and checks that earlier forecasts do not change.

**What would make it better?**
Real usage data first. Then: an interval instead of a point (for example
from the spread of past weekday values), awareness of open backlog, and
handling trend. I would only add complexity that beats the current method
on held-out real data.

## Performance questions

**What was slow and why?**
The forecast loaded every task row the user had and counted in Python,
although it only needs eight weeks. Cost grew with the user's entire
history.

**What did you change?**
Two queries instead: `min(created_at)`, and a grouped count of
completions per day inside the window. Then an index on
`(owner_id, completed_at)` so PostgreSQL reads only the rows in range.

**How did you handle time zones in SQL?**
I did not let PostgreSQL convert them. The application computes the
instant each local day begins and passes those instants as an array;
`width_bucket` assigns each completion to a day by comparison only. Both
implementations therefore use the same time zone rules, and the range
filter stays indexable. Days whose midnight is skipped or repeated, and
even a day that never existed (Samoa, 2011), are covered by tests.

**How do you know the benchmark is fair?**
Same dataset loaded once, same requests, same warm-up, same sample
counts, configurations interleaved across rounds, statistics refreshed
after each index change, a control configuration, and a correctness gate:
the benchmark will not report timings if any configuration returns a
different forecast. The original implementation is still in the code
behind a setting so the "before" stays measurable.

**Why is there little difference for a small user?**
Most of a request is fixed cost: HTTP, token check, loading the user.
The optimisation removes work proportional to task count, so it shows
where there are many tasks. That is also why I report three user sizes
instead of only the flattering one.

**Why not just cache it?**
A cache would have hidden the problem and added invalidation. Fixing the
query made the uncached path fast.

**What is still slow?**
`/api/stats` and `/api/analytics` still aggregate in Python; the same
approach applies. Search is an unindexed substring match. The frontend
bundle is a single 1.25 MB file.

## Testing and delivery questions

**What is your testing strategy?**
Three levels. Unit tests for pure logic (forecast, calculations,
validation, date handling). Integration tests against real PostgreSQL and
Redis in an isolated Compose project, because constraints, locks and Lua
scripts cannot be mocked honestly. Browser tests that drive the real UI
against the real stack for the main journeys and for user isolation.

**How are tests kept away from real data?**
Separate Compose projects with their own networks, volumes and
credentials, an in-memory test database, and a guard that asks PostgreSQL
which database it is connected to and refuses anything but `worklog_test`
before any destructive step.

**Tell me about a bug your tests found.**
A browser test failed about one run in five: after saving, the dialog
stayed open. Tabler ignores a hide request during its 0.3-second opening
animation, so a very fast save lost the close. I reproduced it in a unit
test first, then fixed the wrapper to defer the close until the animation
ends.

**What does CI do?**
Lint, lockfile check, all three test levels, a production image build
with a smoke check, and dependency audits, on GitHub Actions and GitLab.
Be exact about its status: the pipelines are written and have not yet
been run on a real runner unless you have done so since.

**How would you deploy it?**
One EC2 instance behind an Application Load Balancer with an ACM
certificate, the same Compose stack, database backups to S3. Rollback by
returning to the previous tag's images; migrations kept backward
compatible so code can roll back without touching the schema. It is a
documented strategy, not something I have run.

## Questions about limits

**What would you do with another week?**
In order: run and fix the CI pipelines; a Content-Security-Policy;
optimise the two remaining aggregation endpoints the same way; refresh
tokens in an HttpOnly cookie; split the frontend bundle.

**What are you least sure about?**
That the forecast helps real users, since it has only seen synthetic
data; and anything that has not been executed: CI and deployment.

**What would change at 100 times the users?**
Move PostgreSQL to a managed service, run several backend instances
behind the load balancer (the backend holds no state), measure before
deciding on async or caching, add a text index for search, and switch to
keyset pagination.

## Be ready to say how you worked

If asked about your process or tools, including AI assistance, describe it
accurately and in line with the assessment's rules. Whatever the tools,
you are expected to explain every decision above in your own words, so
read the code paths you would be asked about: `auth/rate_limit.py`,
`tasks/repository.py`, `forecasting/forecast.py`, `core/dates.py`,
`lib/api/client.ts` and `AuthProvider.tsx`.

## Where to find things

| Topic | Document |
| --- | --- |
| Requirements and evidence | [compliance-matrix.md](compliance-matrix.md) |
| Diagrams and ERD | [architecture.md](architecture.md) |
| Endpoints | [api.md](api.md) |
| Security design; audit | [security.md](security.md); [security-audit.md](security-audit.md) |
| Forecasting method | [analytics-and-forecasting.md](analytics-and-forecasting.md) |
| Measured results | [performance-and-accuracy-report.md](performance-and-accuracy-report.md) |
| Deployment and rollback | [deployment-aws-ec2.md](deployment-aws-ec2.md) |
| Limits | [known-limitations.md](known-limitations.md) |
