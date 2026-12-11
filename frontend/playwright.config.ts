import { defineConfig, devices } from '@playwright/test'

/*
 * Browser integration tests: a real browser against the real stack
 * (Nginx, FastAPI, PostgreSQL, Redis).
 *
 * They run against the isolated end-to-end stack, never the development
 * one. Start it first from the project root:
 *
 *     docker compose --env-file .env.test -f compose.e2e.yaml up --build --detach --wait
 *
 * E2E_BASE_URL overrides where the application is reached.
 */
const baseURL = process.env.E2E_BASE_URL ?? 'http://127.0.0.1:8081'

export default defineConfig({
  testDir: './e2e',
  // One worker, in order: the tests share one backend and its rate limiter.
  workers: 1,
  fullyParallel: false,
  retries: 0,
  timeout: 30_000,
  expect: { timeout: 7_000 },
  reporter: [['list']],
  outputDir: 'test-results',
  use: {
    baseURL,
    // A fixed zone, so "today" in the browser is the same on every machine.
    timezoneId: 'America/Toronto',
    locale: 'en-CA',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    launchOptions: process.env.E2E_CHROMIUM_PATH
      ? { executablePath: process.env.E2E_CHROMIUM_PATH }
      : {},
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
})
