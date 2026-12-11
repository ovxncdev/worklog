import { expect, test } from '@playwright/test'

import {
  createAccount,
  navLink,
  PASSWORD,
  signIn,
  signOut,
  uniqueEmail,
} from './helpers'

test.describe('authentication', () => {
  test('a signed-out visitor is sent to login, then back to the page they wanted', async ({
    page,
    request,
  }) => {
    const account = await createAccount(request)

    await page.goto('/analytics')
    await expect(page).toHaveURL(/\/login$/)

    await page.getByLabel('Email address').fill(account.email)
    await page.getByLabel('Password', { exact: true }).fill(account.password)
    await page.getByRole('button', { name: 'Sign in' }).click()

    await expect(page).toHaveURL(/\/analytics$/)
    await expect(page.getByRole('heading', { name: 'Analytics' })).toBeVisible()
  })

  test('registering creates a real account and signs in', async ({ page, request }) => {
    const email = uniqueEmail()

    await page.goto('/register')
    await page.getByLabel('Email address').fill(email)
    await page.getByLabel('Password', { exact: true }).fill(PASSWORD)
    await page.getByLabel('Confirm password').fill(PASSWORD)
    await page.getByRole('button', { name: 'Create account' }).click()

    await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible()
    await expect(page.locator('header.navbar')).toContainText(email)

    // The account exists on the server: the API accepts the same details.
    const login = await request.post('/api/auth/login', {
      data: { email, password: PASSWORD },
    })
    expect(login.status()).toBe(200)
  })

  test('registering an address that already has an account is refused', async ({
    page,
    request,
  }) => {
    const account = await createAccount(request)

    await page.goto('/register')
    await page.getByLabel('Email address').fill(account.email.toUpperCase())
    await page.getByLabel('Password', { exact: true }).fill(PASSWORD)
    await page.getByLabel('Confirm password').fill(PASSWORD)
    await page.getByRole('button', { name: 'Create account' }).click()

    await expect(
      page.getByText('An account with this email address already exists.'),
    ).toBeVisible()
    await expect(page).toHaveURL(/\/register$/)
  })

  test('a wrong password shows one generic message', async ({ page, request }) => {
    const account = await createAccount(request)

    await page.goto('/login')
    await page.getByLabel('Email address').fill(account.email)
    await page.getByLabel('Password', { exact: true }).fill('not-the-password')
    await page.getByRole('button', { name: 'Sign in' }).click()

    await expect(page.getByRole('alert')).toHaveText(
      'The email address or password is incorrect.',
    )
    await expect(page).toHaveURL(/\/login$/)

    // An address with no account gets exactly the same message.
    await page.getByLabel('Email address').fill(uniqueEmail())
    await page.getByRole('button', { name: 'Sign in' }).click()
    await expect(page.getByRole('alert')).toHaveText(
      'The email address or password is incorrect.',
    )
  })

  test('repeated failures are rate limited, and the page says how long to wait', async ({
    page,
    request,
  }) => {
    const account = await createAccount(request)
    await page.goto('/login')
    await page.getByLabel('Email address').fill(account.email)
    await page.getByLabel('Password', { exact: true }).fill('not-the-password')

    for (let attempt = 1; attempt <= 5; attempt += 1) {
      const response = page.waitForResponse('**/api/auth/login')
      await page.getByRole('button', { name: 'Sign in' }).click()
      expect((await response).status(), `attempt ${attempt}`).toBe(401)
    }

    // The sixth attempt is refused even with the correct password.
    await page.getByLabel('Password', { exact: true }).fill(account.password)
    await page.getByRole('button', { name: 'Sign in' }).click()

    await expect(page.getByRole('alert')).toHaveText(
      /^Too many failed sign-in attempts\. Try again in 1[45] minutes\.$/,
    )
    await expect(page).toHaveURL(/\/login$/)
  })

  test('the session survives a reload and holds no password', async ({ page, request }) => {
    const account = await createAccount(request)
    await signIn(page, account)

    await page.goto('/tasks')
    await page.reload()

    await expect(page.getByRole('heading', { name: 'Tasks' })).toBeVisible()
    const stored = await page.evaluate(() => ({
      session: JSON.stringify(Object.fromEntries(Object.entries(sessionStorage))),
      local: localStorage.length,
    }))
    expect(stored.session).toContain('accessToken')
    expect(stored.session).not.toContain(account.password)
    expect(stored.local).toBe(0)
  })

  test('signing out ends the session in this browser', async ({ page, request }) => {
    const account = await createAccount(request)
    await signIn(page, account)

    await signOut(page)

    expect(await page.evaluate(() => sessionStorage.length)).toBe(0)

    // Signing in again from here starts at Overview, not at Settings.
    await page.getByLabel('Email address').fill(account.email)
    await page.getByLabel('Password', { exact: true }).fill(account.password)
    await page.getByRole('button', { name: 'Sign in' }).click()
    await expect(page).toHaveURL(/\/$/)

    // And once signed out, protected pages are out of reach, even by URL.
    await signOut(page)
    await page.goto('/tasks')
    await expect(page).toHaveURL(/\/login$/)
    await expect(page.getByText('Sign in to your account')).toBeVisible()
  })

  test('a token the server no longer accepts ends the session with an explanation', async ({
    page,
    request,
  }) => {
    const account = await createAccount(request)
    await signIn(page, account)

    // Corrupt the stored token, as if it had expired or been revoked.
    await page.evaluate(() => {
      const session = JSON.parse(sessionStorage.getItem('worklog.session')!)
      session.accessToken = 'no.longer.valid'
      sessionStorage.setItem('worklog.session', JSON.stringify(session))
    })
    await navLink(page, 'Tasks').click()

    await expect(
      page.getByText('Your session has expired. Sign in again to continue.'),
    ).toBeVisible()
    await expect(page).toHaveURL(/\/login$/)
    expect(await page.evaluate(() => sessionStorage.length)).toBe(0)

    // Signing in again returns to the page that was interrupted.
    await page.getByLabel('Email address').fill(account.email)
    await page.getByLabel('Password', { exact: true }).fill(account.password)
    await page.getByRole('button', { name: 'Sign in' }).click()
    await expect(page).toHaveURL(/\/tasks$/)
  })
})
