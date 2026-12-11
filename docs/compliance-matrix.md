# Assessment compliance matrix

Each requirement, where it is implemented, and what evidence exists.

**Basis.** The requirements are those of the project brief and of the
milestone instructions that followed it, as recorded during development.
Check the wording against the original assessment document before
submitting; if it lists something not in this table, that item has not
been assessed here.

**Reading the "Verified" column.** It says who has actually seen it work:

- **Owner**: reported as working by the project owner on their machine,
  at the milestone named.
- **Sandbox**: run by the implementer in a Linux sandbox without Docker.
- **Not run**: written, never executed.

## Functional requirements

| Requirement | Implementation | Evidence | Verified |
| --- | --- | --- | --- |
| User registration | `POST /api/auth/register`; Register page | `test_auth_api.py`; `e2e/auth.spec.ts` | Owner (M4) |
| Sign-in with JWT | `POST /api/auth/login`, 30-minute HS256 token | `test_auth_api.py`, `test_security.py` | Owner (M4) |
| Current user | `GET /api/auth/me`; header and Settings page | `test_auth_api.py` | Owner (M4) |
| Protected routes; redirect to sign-in | `RequireAuth` / `GuestOnly`; API returns `401` | `authFlow.test.tsx`; `e2e/auth.spec.ts` | Owner (M4) |
| Sign-out clears user state | Token removed, query cache cleared | `authFlow.test.tsx`; `e2e/dashboard.spec.ts` (second user, same tab) | Owner (M4) |
| Task create, read, update, delete | Five endpoints under `/api/tasks`; Tasks page with modals | `test_tasks_api.py`; `e2e/tasks.spec.ts` | Owner (M4) |
| Search, filter, sort, pagination | Server-side, in `tasks/repository.py` | `test_tasks_listing.py`; `e2e/tasks.spec.ts` | Owner (M4) |
| Data persists | PostgreSQL, named volume | `e2e/tasks.spec.ts` (reload) | Owner (M4) |
| Strict per-user ownership | Every task query filtered by the token's user; `404` for others' tasks | `test_tasks_ownership.py`; one isolation test per statistics endpoint; `e2e/dashboard.spec.ts` | Owner (M4) |
| Dashboard statistics | `GET /api/stats`; Overview page | `test_stats_analytics_api.py`, `test_analytics_calculations.py` | Owner (M4) |
| Analytics over 7, 30, 90 days | `GET /api/analytics`; Analytics page | Same; `pages.test.tsx` | Owner (M4) |
| Predictive analytics: 7-day completion forecast | `GET /api/forecast`; weekday average with fallbacks; Forecast page | `test_forecast.py`, `test_forecast_api.py` (run for both aggregation modes) | Owner (M4, M5.1) |
| No fabricated statistics, trends or confidence scores | All figures computed by the backend from stored tasks; no confidence field exists | Code review; `analytics-and-forecasting.md` | Owner (M4) |
| Loading, error and empty states | `QueryContent`, `LoadingState`, `ErrorState` | `pages.test.tsx` | Owner (M4) |

## Technical requirements

| Requirement | Implementation | Evidence | Verified |
| --- | --- | --- | --- |
| React, TypeScript, Vite, React Router | `frontend/` | `npm run build` | Owner |
| Tabler UI (Bootstrap 5), Tabler outline icons, native components | `@tabler/core`, `@tabler/icons-react`; one small theme file | [screenshots.md](screenshots.md) | Owner (visual approval M2) |
| Python, FastAPI, SQLAlchemy, Alembic | `backend/src/worklog`, `backend/alembic` | Test suite | Owner |
| PostgreSQL as source of truth | Only persistent store; constraints in the schema | `test_tasks_schema.py`, `test_users_schema.py`, `test_migrations.py` | Owner |
| Redis exclusively for login rate limiting | The only data kept in Redis is the login attempt counters (`auth/rate_limit.py`). The one other use is the readiness probe's ping. The benchmark stack has no Redis at all | Code search; `compose.bench.yaml` | Owner (M5.1) |
| JWT authentication | PyJWT, HS256, pinned algorithm | `test_security.py` | Owner |
| Argon2id password hashing | argon2-cffi | `test_security.py`, `test_auth_api.py` | Owner |
| Layered modular monolith: auth, tasks, analytics, forecasting | `modules/*/{router,service,repository,schemas}.py` | [architecture.md](architecture.md) | Owner |
| REST API | 13 endpoints | [api.md](api.md), [openapi.json](openapi.json) | Owner |
| No microservices, Kafka, Kubernetes | Four containers, one backend process | `compose.yaml` | Owner |
| Docker and Docker Compose | Two Dockerfiles, four isolated Compose projects | `docker compose up` | Owner |
| Pytest | 705 tests (300 unit, 405 integration) | `compose.test.yaml` | Sandbox: 705 passed. Owner: last reported total was 520 (M3.5); rerun to confirm 705 |
| Vitest | 174 tests | `npm test` | Sandbox: 174 passed. Owner: reported M4 working; rerun to confirm 174 |
| Playwright | 18 browser tests against the full stack | `compose.e2e.yaml`, `npm run test:e2e` | Sandbox: 18 passed, eight runs in a row, through Vite's proxy rather than Nginx. Owner: rerun through Nginx to confirm |
| GitHub Actions | `.github/workflows/ci.yml` | [ci-cd.md](ci-cd.md) | **Not run** |
| GitLab CI/CD | `.gitlab-ci.yml` | [ci-cd.md](ci-cd.md) | **Not run** |

## Security requirements

| Requirement | Implementation | Evidence | Verified |
| --- | --- | --- | --- |
| No hardcoded credentials or secrets | All from `.env`; no defaults in code | [security-audit.md](security-audit.md), secrets table | Sandbox (search) |
| `.env.example` and secure secret generation | `.env.example`, `scripts/New-EnvFiles.ps1`, `scripts/new-env-files.sh` | README | Owner (PowerShell script); Sandbox (shell script) |
| PostgreSQL and Redis ports internal | `data` network is `internal`; no `ports` on either | `compose.yaml` | Owner |
| Application ports bound to loopback | `127.0.0.1:8080`, `127.0.0.1:8000` | `compose.yaml` | Owner |
| Test database isolated from development | Separate Compose projects; guard checks the connected database is exactly `worklog_test` | `test_database_guard.py` | Owner |
| No passwords in browser storage | Only the access token, in `sessionStorage` | `tokenStorage.test.ts` | Owner (M4) |
| Password hashes never exposed | No such field in any response model | `test_auth_api.py`, `test_security_regressions.py` | Sandbox (new test); Owner (earlier tests) |
| Generic invalid-credentials message | One `401` for unknown, wrong and inactive | `test_auth_api.py` | Owner |
| Login rate limiting | 5 per account, 20 per IP, 15 minutes; atomic under simultaneous attempts | `test_login_rate_limit.py` | Sandbox (M5.3 redesign); Owner (earlier behaviour) |
| Defined behaviour when Redis is down | Fail closed, `503` | `test_redis_outage.py` | Owner |
| Client forwarding headers not trusted | Only `X-Real-IP` from the configured proxy | `test_client_ip.py` | Owner |
| Dependency scanning | `pip-audit`, `npm audit`; also in CI | [security-audit.md](security-audit.md) | Sandbox: no known vulnerabilities on 8 Dec 2026 |

## Performance and evaluation requirements

| Requirement | Implementation | Evidence | Verified |
| --- | --- | --- | --- |
| Reproducible synthetic dataset | `benchmarks/dataset.py`, seeded, fingerprinted | `test_benchmark_dataset.py` | Owner: 239,680 tasks, 203 users |
| Baseline preserved | `WORKLOG_FORECAST_AGGREGATION=python` | `test_forecast_aggregation.py` | Owner |
| SQL aggregation | `tasks/repository.py` (`width_bucket`) | Same | Owner |
| Composite index via Alembic | Migration `c41d7e9a2b60` | `test_migrations.py` | Owner |
| Median and p95 before and after | `benchmarks/forecast_performance.py` | `docs/results/forecast-performance.md` | Owner: large user median 159.10 ms to 4.30 ms |
| Equivalent results | Benchmark refuses to report otherwise; tests compare both on generated histories in seven time zones | `docs/results/forecast-performance.md` | Owner: identical in all four configurations |
| No caching | None anywhere; Redis absent from the benchmark stack | [forecast-performance.md](forecast-performance.md) | Owner |
| Chronological holdout, no leakage | `benchmarks/forecast_accuracy.py` | `test_forecast_accuracy.py` (leak test) | Owner |
| MAE against a moving-average baseline, zero days included | Same | `docs/results/forecast-accuracy.md` | Owner: 1.276 against 1.786 |
| Methodology and limitations documented | [forecast-performance.md](forecast-performance.md), [forecast-accuracy.md](forecast-accuracy.md) | | |

## Design requirements

| Requirement | Implementation | Verified |
| --- | --- | --- |
| Light vertical sidebar, white sidebar on light grey workspace | Tabler combined layout | Owner (approved M1) |
| Primary blue `#206BC4` | `styles/theme.css` | Owner |
| Native Tabler typography, spacing, thin borders, compact tables | No custom component CSS | Owner (approved M2.1 to M2.4) |
| Monochrome outline icons | `@tabler/icons-react` | Owner |
| Restrained blue and grey charts | `chartTheme.ts` | Owner (approved M2.2, M2.3) |
| Responsive | Tabler grid and collapsing sidebar | Owner; [screenshot](screenshots/09-overview-mobile.png) |
| No gradients, glassmorphism, glow, Tailwind or shadcn | None used | Owner |
| Approved design unchanged in M3 to M5 | M4 changed data sources only; M5.3 changed modal timing only | Browser tests; screenshots |

## Documentation requirements

| Requirement | Document |
| --- | --- |
| Assessment compliance matrix | This file |
| Architecture diagram | [architecture.md](architecture.md) |
| Database ERD | [architecture.md](architecture.md#database), [database-schema.md](database-schema.md) |
| Local setup instructions | [README](../README.md) |
| API documentation | [api.md](api.md), [openapi.json](openapi.json), `/api/docs` |
| Measured performance and accuracy reports | [performance-and-accuracy-report.md](performance-and-accuracy-report.md), [results/](results/) |
| AWS EC2 deployment and rollback strategy | [deployment-aws-ec2.md](deployment-aws-ec2.md) |
| Dashboard screenshots | [screenshots.md](screenshots.md) |
| Known limitations | [known-limitations.md](known-limitations.md) |
| Interview preparation guide | [interview-guide.md](interview-guide.md) |
| Security design and audit | [security.md](security.md), [security-audit.md](security-audit.md) |
| CI/CD | [ci-cd.md](ci-cd.md) |

## Not met, or met only on paper

- **CI/CD has not run.** The definitions exist; a pipeline result does not.
- **Deployment is a strategy only.** Nothing is deployed.
- **Forecast accuracy is shown on synthetic data only.**
- **Third-party verification** of security: none.
