# CI/CD

Two equivalent pipeline definitions are provided:

- GitHub Actions: `.github/workflows/ci.yml`
- GitLab CI/CD: `.gitlab-ci.yml`

**Status: written, not yet run.** Neither file has been executed. They
were written without access to a GitHub or GitLab runner and checked only
for valid YAML; the shell scripts they call were run on Linux. The first
pipeline run on each platform is the real test, and small corrections
(an action version, a runner setting) may be needed. Record the outcome
here once it has run.

Both are continuous integration only. There is no deployment job: deploying
is a manual, documented procedure
([deployment-aws-ec2.md](deployment-aws-ec2.md)).

## What runs

| Job | What it does | Same as locally |
| --- | --- | --- |
| `repository` | Lockfiles are committed; no `.env` file is tracked; no obsolete file exists | `scripts/check-obsolete-files.sh` |
| `backend` | Builds the test image from `uv.lock`; `uv lock --check`; `ruff check` and `ruff format --check`; the full test suite against isolated PostgreSQL and Redis | `docker compose --env-file .env.test -f compose.test.yaml run --rm --build tests` |
| `frontend` | `npm ci`; lint; unit tests; type-check and production build | `npm ci; npm run lint; npm test; npm run build` |
| `images` | Builds the production images, starts the development stack, checks that the API answers through Nginx | `docker compose up --build` |
| `browser` | Starts the isolated end-to-end stack and runs the Playwright tests in Chromium | `docker compose ... -f compose.e2e.yaml up`, `npm run test:e2e` |
| `audit` | `npm audit` and `pip-audit` against the lockfiles | See [security-audit.md](security-audit.md) |

Triggers: pushes to the default branch, pull or merge requests, manual
runs, and (GitHub) a weekly schedule so new advisories are noticed without
a code change. In GitLab, create a pipeline schedule in the project
settings for the same effect.

`browser` waits for `backend` and `frontend` to pass, since it is the
slowest job and pointless if they fail.

## A failing test fails the pipeline

- Every job is a list of commands, and the job fails on the first one that
  exits non-zero. No check has `continue-on-error`, `allow_failure` or
  `|| true`.
- `docker compose run` exits with the exit code of the container it ran,
  so a failing pytest run fails the `backend` job.
- `pytest`, `vitest run`, `playwright test`, `tsc`, `oxlint`, `ruff`,
  `npm audit` and `pip-audit` all exit non-zero on failure or findings.
- In the GitLab `browser` job the tests run in a separate container;
  `docker start --attach` exits with that container's exit code.
- The only `|| true` and `if: always()` uses are in clean-up and
  log-collection steps, which run after the result is already decided.

To see it for yourself, push a branch with one assertion deliberately
broken and confirm the pipeline goes red.

## Reproducible dependencies

| | Lockfile | Installed with | Effect |
| --- | --- | --- | --- |
| Backend | `backend/uv.lock` | `uv sync --frozen` (in the Dockerfile) | Exactly the locked versions and hashes; the lockfile is never rewritten |
| Frontend | `frontend/package-lock.json` | `npm ci` | Exactly the locked versions; fails if the lockfile and `package.json` disagree |

- `uv lock --check` fails the `backend` job if `pyproject.toml` was
  changed without updating the lockfile.
- The `repository` job fails if either lockfile is missing.
- Both lockfiles must be committed. `frontend/package-lock.json` is
  created by `npm install` on the developer's machine and is not part of
  the delivered ZIP packages, so check that it is tracked:
  `git ls-files frontend/package-lock.json`.
- Base images are pinned by tag (`python:3.11-slim`, `node:22-alpine`,
  `postgres:18-alpine`, `redis:8.4-alpine`, uv `0.11.32`), not by digest.
  A tag can be republished, so builds are repeatable but not bit-for-bit
  identical over time.

## Secrets in CI

None are stored. The stacks need a database password, a Redis password and
a JWT secret to start; `scripts/new-env-files.sh` generates random ones at
the start of each job, exactly like `New-EnvFiles.ps1` does locally, and
they disappear with the runner. No repository or project secret has to be
configured.

## Platform notes

**GitHub Actions.** Uses `ubuntu-latest`, which has Docker and Compose.
Actions used: `actions/checkout@v6`, `actions/setup-node@v6`,
`actions/upload-artifact@v4`. Check these majors are current when first
enabling the workflow. `permissions: contents: read` gives the token
read-only access.

**GitLab CI/CD.** Docker jobs use `docker:27` with the `docker:27-dind`
service, which needs a privileged runner (GitLab.com's shared Linux
runners qualify). With Docker-in-Docker, ports published by Compose are
not reachable from the job's own container, so the browser tests run in a
`node:22-bookworm` container attached to the end-to-end stack's network
and address Nginx as `http://frontend:8080`.

## What the pipelines do not do

- Deploy anything.
- Push images to a registry.
- Run the performance benchmark or the accuracy evaluation. Both are
  run on demand; timing on shared CI runners would not be meaningful.
- Scan images for operating-system vulnerabilities.
- Measure test coverage.
