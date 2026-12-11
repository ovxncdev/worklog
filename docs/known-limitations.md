# Known limitations

Everything that is known not to be done, not to be covered, or not to have
been verified, in one place. Details are in the linked documents.

## Not verified

These are statements about evidence, not about quality. See also
"Verification status" in the [README](../README.md).

- **The CI pipelines have never run.** Both definitions were written
  without access to a runner. [ci-cd.md](ci-cd.md)
- **Nothing has been deployed.** The AWS document is a strategy.
  [deployment-aws-ec2.md](deployment-aws-ec2.md)
- **The security audit was done by the code's author**, not an independent
  party. [security-audit.md](security-audit.md)
- **The PowerShell scripts were written on Linux** and first executed on
  the owner's machine.
- **Performance was measured on one machine**, without concurrent load.
  [performance-and-accuracy-report.md](performance-and-accuracy-report.md)
- **Forecast accuracy was measured on synthetic data only.**
  [forecast-accuracy.md](forecast-accuracy.md)

## Product

- One user per account: no teams, sharing, roles or administration.
- Tasks have a title, description, status and priority. No due dates,
  tags, attachments, subtasks, comments or reminders.
- No password reset, email verification, email change, account deletion
  from the UI, or multi-factor authentication.
- English only. Dates follow the browser's locale; the time zone is the
  browser's.
- No offline use and no live updates: data refreshes on navigation and
  when the tab regains focus.

## Security

Full list in [security.md](security.md).

- The access token is in `sessionStorage`, readable by any script that
  runs in the page.
- No Content-Security-Policy header.
- No HTTPS in the local stack; TLS must be terminated in front of Nginx
  in any real deployment.
- No refresh tokens (a session lasts 30 minutes), no server-side logout or
  token revocation, no key rotation without signing everyone out.
- Registration reveals whether an address is registered and is not rate
  limited.
- Per-account lockout can be used to block a known address from signing
  in for up to 15 minutes.
- Fixed-window rate limiting allows up to twice the limit across a window
  boundary.
- Behind a load balancer, per-IP limiting needs Nginx `real_ip`
  configuration that is not in place.
- No audit log of sign-ins or changes.

## Forecasting and analytics

Full list in [analytics-and-forecasting.md](analytics-and-forecasting.md).

- The forecast is a weekday average over at most eight weeks. It has no
  trend, no holidays, and no knowledge of how many tasks are open; it can
  predict completions when nothing is left to complete.
- It reports no confidence or error estimate.
- It needs 7 days of history to predict anything and 14 for the weekday
  method.
- History follows the current data: reopening or deleting a completed task
  changes the past the forecast learns from.
- Accuracy has been evaluated on generated data in which most users have
  the weekly rhythm the method assumes.

## Performance and scale

- Only the forecast was optimised. `/api/stats` and `/api/analytics` load
  every task row of the user and aggregate in Python, so they slow down
  linearly with the user's task count.
- Search is a case-insensitive substring match without a text index; it
  scans the user's tasks.
- Page-number pagination: deep pages get slower, and the list is capped at
  page 10,000.
- The backend is synchronous: one request occupies one worker thread.
- One backend process and one database. No horizontal scaling has been set
  up or tested.
- The frontend is delivered as a single JavaScript bundle of about
  1.25 MB (uncompressed); no code splitting. Nginx does not enable gzip.
- No load test has been done.

## Operations

- No deployment automation, no image registry, no monitoring, no alerting,
  no backups configured. The strategy for each is described, not built.
- Base images are pinned by tag, not digest.
- Logs go to container stdout only.
- No test coverage measurement.
- Browser tests run in Chromium only.

## Process

- The frontend lockfile (`package-lock.json`) is generated on the owner's
  machine and was never part of a delivered package. It must be committed.
- Earlier packages were extracted over one another, which can leave
  removed files behind. `scripts/obsolete-files.txt` lists them and
  `scripts/Remove-ObsoleteFiles.ps1` deletes them.
