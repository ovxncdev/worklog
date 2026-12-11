# Screenshots

The application as built, one image per page.

**How these were taken.** With a headless Chromium (Playwright) against
the production build of this code and a real backend and database, in the
implementer's Linux sandbox on 8 December 2026, at 1440 px width (and
390 px for the mobile image). The account shown, `demo.user@example.com`,
holds 293 synthetic tasks from the project's own data generator
(`backend/benchmarks/dataset.py`). Every number and chart in the images is
what the application computed from those tasks; nothing was edited.

They were not taken on the project owner's machine or through the Nginx
container. Fonts and rendering can differ slightly from Windows browsers.

| Page | Image |
| --- | --- |
| Sign in | [screenshots/01-login.png](screenshots/01-login.png) |
| Register | [screenshots/02-register.png](screenshots/02-register.png) |
| Overview | [screenshots/03-overview.png](screenshots/03-overview.png) |
| Tasks | [screenshots/04-tasks.png](screenshots/04-tasks.png) |
| Analytics | [screenshots/05-analytics.png](screenshots/05-analytics.png) |
| Forecast | [screenshots/06-forecast.png](screenshots/06-forecast.png) |
| Settings | [screenshots/07-settings.png](screenshots/07-settings.png) |
| Create task dialog | [screenshots/08-create-task.png](screenshots/08-create-task.png) |
| Overview on a phone-width screen | [screenshots/09-overview-mobile.png](screenshots/09-overview-mobile.png) |

## Overview

![Overview dashboard](screenshots/03-overview.png)

## Tasks

![Tasks page](screenshots/04-tasks.png)

## Analytics

![Analytics page](screenshots/05-analytics.png)

## Forecast

![Forecast page](screenshots/06-forecast.png)

## Settings

![Settings page](screenshots/07-settings.png)

## Sign in

![Sign-in page](screenshots/01-login.png)
