# Security audit (M5.3)

A review of authentication, task ownership, input validation, secret
handling and dependencies, carried out on 8 December 2026 against the code
in this repository.

**What kind of audit this is.** A code review and a set of hostile-input
probes by the project's own implementer, in a Linux development sandbox
(PostgreSQL 16, Redis, no Docker). It is not an independent penetration
test, and nothing here was run against a deployed system. The design
itself is described in [security.md](security.md); this file records what
was checked, what was found and what was changed.

## Summary

| # | Finding | Severity | Status |
| --- | --- | --- | --- |
| 1 | Simultaneous login attempts could exceed the rate limit | Medium | Fixed |
| 2 | A null character in the login email caused HTTP 500 | Low | Fixed |
| 3 | Database error messages (logged) quoted statement parameters | Low | Fixed |
| 4 | A dialog could stay open after a successful save (found by the browser tests; not a security issue) | Low | Fixed |
| 5 | No Content-Security-Policy header | Low | Open, documented |
| 6 | Token readable by scripts in `sessionStorage` | Accepted risk | Open, documented |
| 7 | Registration reveals whether an address is registered, and is not rate limited | Accepted risk | Open, documented |

No finding allowed one user to read or change another user's data, to
sign in without a password, or to obtain a secret.

Dependency scans found no known vulnerabilities (details below).

## Findings and fixes

### 1. Simultaneous login attempts could exceed the rate limit

**What.** The limiter read the failure counters, then the password was
verified (about 0.1 s, Argon2id), then a failure was recorded. Requests
sent at the same instant all passed the first step before any of them
reached the last, so a burst of parallel guesses got more than five tries
at an account.

**Fix.** The attempt is now counted *before* the password is verified, in
one atomic Lua script that checks both counters and increments both only
if there is room. A correct password takes its own attempt back. See
"Simultaneous attempts" in [security.md](security.md).

**Evidence.** `test_login_rate_limit.py`: 40 threads released together
against one account, exactly 5 get through; 30 against one IP address with
a limit of 7, exactly 7; 12 simultaneous wrong passwords through the HTTP
API give five `401` and seven `429`.

### 2. A null character in the login email caused HTTP 500

**What.** `POST /api/auth/login` deliberately accepts any string as the
email, so that malformed addresses fail like wrong passwords. An address
containing U+0000 reached the database lookup, which PostgreSQL rejects,
and the request ended as an unhandled error: `500` instead of `401`. The
response body was the generic "Internal server error." and revealed
nothing, but the request was logged as a crash and the status differed
from an ordinary failure.

**Fix.** Such an address cannot belong to an account, so it now takes the
same path as any other unknown address: a dummy hash is verified, the
attempt is counted, and the response is the ordinary `401`.

**Evidence.** `test_security_regressions.py`, four variants, plus a check
that such attempts are rate limited like any other.

### 3. Database error messages quoted statement parameters

**What.** SQLAlchemy appends a failing statement's parameters to the
exception message, and unhandled exceptions are logged. Parameters can be
email addresses, task text or a password hash. Finding 2 was the only way
found to trigger such an error from outside, and it logged the submitted
email address.

**Fix.** The engine is created with `hide_parameters=True`. The SQL text
is still logged; the values are not.

**Evidence.** `test_database_error_messages_do_not_contain_parameter_values`.

### 4. A dialog could stay open after a successful save

Not a security issue; recorded here because the regression run found it.
One browser test failed about one run in five: after "Create task" the
task was saved and listed, but the dialog was still open. Tabler ignores a
request to hide a modal while its 0.3-second opening animation is running.
A save that completed inside that time (an automated test, or a person
pressing Enter immediately in the edit dialog) left the dialog open.

**Fix.** `components/ui/Modal.tsx` remembers a close requested during the
opening animation and carries it out when the animation ends. Appearance
and behaviour are otherwise unchanged.

**Evidence.** `Modal.test.tsx` reproduces it (the test fails without the
fix). The browser suite then passed eight consecutive runs.

A second intermittent failure in the same suite was a fault in a test, not
in the application (it looked for "No tasks yet." before the page change
had finished), and was corrected in `e2e/dashboard.spec.ts`.

## What was checked

### Authentication

| Check | Result |
| --- | --- |
| Passwords hashed with Argon2id, per-hash salt | Yes; a test reads the stored value |
| Password or hash in any response | No; no response model has such a field, and a test searches every auth response |
| Password echoed in validation errors | No; custom `422` handler omits input values |
| Unknown email, wrong password, inactive account distinguishable | No; same status, body and headers; dummy hash verified for unknown emails |
| JWT algorithm pinned (`alg: none`, other algorithms) | Yes; `algorithms=["HS256"]` on verification; tested |
| Signature, expiry, issuer, audience, required claims verified | Yes; tested individually |
| Token for a deleted or deactivated user | Refused on the next request; tested |
| Token accepted from anywhere but the `Authorization` header | No; query string and cookie are ignored; tested on five endpoints |
| JWT secret strength | At least 32 bytes enforced at start-up; generated as 32 random bytes |
| Rate limiting bypass by forged `X-Forwarded-For` / `X-Real-IP` | No; headers believed only from the configured proxy; tested |
| Rate limiting bypass by simultaneous requests | Was possible; fixed (finding 1) |
| Behaviour when Redis is down | Login refused with `503`; tested |
| Server-managed fields settable at registration (`id`, `is_active`, `password_hash`, `created_at`) | No; ignored; tested |

### Task ownership

Every statement that reads or writes `tasks` was read. Each one is
restricted to the authenticated user's id, which comes from the verified
token and never from the request.

| Operation | Where | Owner restriction |
| --- | --- | --- |
| List, search, filter, sort, count | `repository.owned_tasks` | `WHERE owner_id = :user` is the starting point of every list query |
| Get, update, delete one task | `repository.get_task` | Looked up by `id` **and** `owner_id`; another user's id gives `404`, the same as a missing task |
| Create | `service.create_task` | `owner_id` set from the token; the request model has no such field and rejects unknown fields |
| Statistics and analytics | `repository.list_task_facts` | `WHERE owner_id = :user` |
| Forecast: first task | `repository.first_created_at` | `WHERE owner_id = :user` |
| Forecast: daily counts | `repository.completion_counts_statement` | `WHERE owner_id = :user` |

There is no query on `tasks` without an owner condition, no endpoint that
takes a user id as input, and no administrative role. Existing tests
(`test_tasks_ownership.py`, and one per statistics endpoint) create two
users and check that neither can see, change, delete or influence the
other's data. The browser suite repeats this through the UI, signing in as
a second user in the same tab.

### Input validation

Requests sent to a running instance, and the status returned:

| Input | Result |
| --- | --- |
| Null character in task title, description, search, time zone | `422` |
| Null character in registration email | `422` |
| Null character in login email | `401` (was `500`: finding 2) |
| Lone UTF-16 surrogate in JSON | `422` |
| Body that is not JSON, or not an object | `422` |
| 2 MB password | `422` (limit 1,024 on login, 128 on registration) |
| Unknown field in a task (`owner_id`, `id`, `completed_at`) | `422` |
| Task id that is not a UUID | `422` |
| `sort` outside the six allowed fields | `422` |
| `page_size` above 100, `page` above 10,000 | `422` |
| `days` other than 7, 30, 90 | `422` |
| Time zone: unknown name, path (`../../etc/passwd`), 5,000 characters | `422` |
| SQL in search text (`'; DROP TABLE tasks; --`, `' OR '1'='1`) | `200`, no match: all values are bound parameters |
| `%` and `_` in search text | `200`, matched literally: wildcards are escaped |
| HTML in a task title | `201`, stored and returned as text in JSON |

**Cross-site scripting.** The API stores text as given. The frontend
renders it through React, which escapes text, and the source contains no
`dangerouslySetInnerHTML`, `innerHTML` or `eval`. A CSP would be a second
line of defence (finding 5).

**Database constraints** back the application rules (allowed status and
priority values, non-blank title, completion date consistent with status,
normalized unique email), so a bug in validation cannot store invalid rows.

### Secrets

| Check | Method | Result |
| --- | --- | --- |
| Secrets in the source tree | Pattern search for keys, tokens, private-key headers, long literals assigned to password/secret/token names | None outside test placeholders |
| Secrets in any delivered package | Listed every ZIP for `.env` files | None; only `.env.example`, which has empty values |
| `.env` files ignored by Git and by Docker builds | `.gitignore`, both `.dockerignore` files | Yes |
| Secrets have defaults in code | `config.py` | No; the application does not start without them |
| Secrets in the frontend bundle | The frontend reads no environment variables at build or run time | None |
| Secrets in logs or `repr` | `SecretStr`; tests print the settings object | Masked |
| Secrets in error responses | Generic `500`; `422` omits input | None |
| Password hashes or emails in logs | Finding 3 | Fixed |
| CI secrets | Pipelines generate throwaway values per run; no stored secret is used | None needed |

Not done: a scan of Git history, because the audit had no access to the
repository's history. Run it locally (below).

### Dependencies

Run on 8 December 2026, in the audit sandbox, against the lockfiles.

| Scope | Tool | Input | Result |
| --- | --- | --- | --- |
| Backend, runtime and development | `pip-audit` 2.10.1 | `uv.lock`, exported with hashes | No known vulnerabilities found |
| Frontend, runtime and development | `npm audit` | `package-lock.json` generated in the sandbox from `package.json` | found 0 vulnerabilities |

Two caveats. A scan is a statement about one day: advisories are published
continuously, so the CI pipeline repeats both scans on every run and
weekly. And the frontend lockfile scanned here was the sandbox's, not the
one on the developer's machine, which is the one that counts; the commands
below scan that one.

Licences of the direct dependencies. Backend: MIT, except uvicorn
(BSD-3-Clause), tzdata (Apache-2.0), email-validator (Unlicense) and
psycopg (LGPL-3.0, used unmodified as a library). Frontend: MIT, except
TypeScript and Playwright (Apache-2.0) and ApexCharts, which has its own
dual licence (see `frontend/README.md`).

## Repeating the checks (PowerShell, project root)

```powershell
# Frontend dependencies
cd frontend; npm audit; cd ..

# Backend dependencies (inside the test image, so nothing is installed locally)
docker build --target test --tag worklog-backend-test backend
docker run --rm worklog-backend-test sh -c "uv export --frozen --no-emit-project --format requirements-txt --output-file /tmp/requirements.txt --quiet && uv tool run pip-audit==2.10.1 --requirement /tmp/requirements.txt --require-hashes --disable-pip"

# No environment file is tracked by Git (expect no output)
git ls-files | Select-String -Pattern '(^|/)\.env($|\.)' | Where-Object { $_ -notmatch '\.env\.example$' }

# No environment file was ever committed (expect no output)
git log --all --diff-filter=A --name-only --format= | Select-String -Pattern '(^|/)\.env($|\.)' | Where-Object { $_ -notmatch '\.env\.example$' }

# Security regression tests are part of the normal suite
docker compose --env-file .env.test -f compose.test.yaml run --rm --build tests
```

## Open items

- **Content-Security-Policy** (finding 5). Needs a policy tested against
  Tabler and ApexCharts in a real browser through Nginx.
- **HTTPS.** The local stack has none. See
  [deployment-aws-ec2.md](deployment-aws-ec2.md).
- **Token storage, logout, refresh, registration limits, password reset.**
  Design limits, listed in [security.md](security.md) and
  [known-limitations.md](known-limitations.md).
- **Independent review.** Everything above was checked by the author of
  the code.
