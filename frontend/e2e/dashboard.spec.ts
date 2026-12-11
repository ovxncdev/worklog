import { expect, test } from '@playwright/test'

import {
  createAccount,
  createTasks,
  createTaskThroughUi,
  navLink,
  signIn,
  signOut,
  statCard,
  taskRow,
} from './helpers'

test.describe('dashboard, analytics and forecast', () => {
  test('a new account sees empty states, not sample data', async ({ page, request }) => {
    const account = await createAccount(request)
    await signIn(page, account)

    await expect(statCard(page, 'Total tasks')).toHaveText('0')
    await expect(statCard(page, 'Completed tasks')).toHaveText('0')
    await expect(statCard(page, 'Pending tasks')).toHaveText('0')
    await expect(statCard(page, 'Average completion time')).toHaveText('—')
    await expect(page.getByText('No tasks were completed in this period.')).toBeVisible()
    await expect(page.getByText('No tasks yet.').first()).toBeVisible()

    await navLink(page, 'Analytics').click()
    await expect(
      page.getByText('0 tasks completed in the last 30 days, by completion date'),
    ).toBeVisible()
    await expect(page.getByText('No tasks were created in the last 30 days.').first()).toBeVisible()

    await navLink(page, 'Forecast').click()
    await expect(page.getByText('Not enough history to forecast')).toBeVisible()
    await expect(page.getByText(/at least 7 days of complete history/)).toBeVisible()
  })

  test('statistics follow task changes without a reload', async ({ page, request }) => {
    const account = await createAccount(request)
    await createTasks(request, account, [
      { title: 'First', status: 'todo' },
      { title: 'Second', status: 'in-progress' },
    ])
    await signIn(page, account)
    await expect(statCard(page, 'Total tasks')).toHaveText('2')
    await expect(statCard(page, 'Completed tasks')).toHaveText('0')

    // Create a completed task on the Tasks page...
    await navLink(page, 'Tasks').click()
    await createTaskThroughUi(page, { title: 'Third', status: 'done', priority: 'high' })

    // ...and the Overview, visited by in-app navigation, already reflects it.
    await navLink(page, 'Overview').click()
    await expect(statCard(page, 'Total tasks')).toHaveText('3')
    await expect(statCard(page, 'Completed tasks')).toHaveText('1')
    await expect(statCard(page, 'Pending tasks')).toHaveText('2')
    await expect(statCard(page, 'Average completion time')).not.toHaveText('—')
    await expect(page.locator('.apexcharts-canvas')).toHaveCount(2)
    await expect(page.locator('tbody tr td:first-child').first()).toHaveText('Third')

    // Analytics counts it today, in every window.
    await navLink(page, 'Analytics').click()
    await expect(
      page.getByText('1 task completed in the last 30 days, by completion date'),
    ).toBeVisible()
    await expect(
      page.getByText('3 tasks created in the last 30 days, by priority'),
    ).toBeVisible()
    await page.getByRole('button', { name: 'Last 7 days' }).click()
    await expect(
      page.getByText('1 task completed in the last 7 days, by completion date'),
    ).toBeVisible()

    // Delete it again: the numbers go back.
    await navLink(page, 'Tasks').click()
    await taskRow(page, 'Third').getByRole('button', { name: /^Actions for/ }).click()
    await taskRow(page, 'Third').getByRole('button', { name: 'Delete' }).click()
    await page.locator('.modal.show').getByRole('button', { name: 'Delete task' }).click()
    await expect(taskRow(page, 'Third')).toHaveCount(0)

    await navLink(page, 'Overview').click()
    await expect(statCard(page, 'Total tasks')).toHaveText('2')
    await expect(statCard(page, 'Completed tasks')).toHaveText('0')
    await expect(statCard(page, 'Average completion time')).toHaveText('—')
  })

  test('analytics and forecast requests carry the browser time zone', async ({
    page,
    request,
  }) => {
    const account = await createAccount(request)

    // The Overview asks for analytics as soon as it loads.
    const analytics = page.waitForRequest((r) => r.url().includes('/api/analytics'))
    await signIn(page, account)
    expect(new URL((await analytics).url()).searchParams.get('tz')).toBe('America/Toronto')

    const forecast = page.waitForRequest((r) => r.url().includes('/api/forecast'))
    await navLink(page, 'Forecast').click()
    expect(new URL((await forecast).url()).searchParams.get('tz')).toBe('America/Toronto')
  })
})

test.describe('per-user isolation', () => {
  test('one user never sees another user\'s tasks or numbers, even in the same tab', async ({
    page,
    request,
  }) => {
    const alice = await createAccount(request)
    const bob = await createAccount(request)
    await createTasks(request, alice, [
      { title: 'Alice private plan', status: 'done' },
      { title: 'Alice second task' },
    ])

    // Alice sees her own data.
    await signIn(page, alice)
    await expect(statCard(page, 'Total tasks')).toHaveText('2')
    await navLink(page, 'Tasks').click()
    await expect(taskRow(page, 'Alice private plan')).toBeVisible()

    // Bob signs in next, in the same tab, with Alice's pages just rendered.
    await signOut(page)
    await signIn(page, bob)

    await expect(page.locator('header.navbar')).toContainText(bob.email)
    await expect(statCard(page, 'Total tasks')).toHaveText('0')
    await expect(statCard(page, 'Completed tasks')).toHaveText('0')
    await expect(page.getByText('Alice private plan')).toHaveCount(0)

    await navLink(page, 'Tasks').click()
    // Wait for the Tasks page itself first. The Overview also shows
    // "No tasks yet." (twice), and it is still on screen for a moment
    // after the click.
    await expect(page).toHaveURL(/\/tasks$/)
    await expect(page.getByText('Showing 0 to 0 of 0 tasks')).toBeVisible()
    await expect(page.getByText('No tasks yet.')).toHaveCount(1)
    await page.getByLabel('Search tasks by title').fill('Alice')
    await expect(page.getByText('No tasks match the current search and filters.')).toBeVisible()

    await navLink(page, 'Analytics').click()
    await expect(
      page.getByText('0 tasks completed in the last 30 days, by completion date'),
    ).toBeVisible()

    // The server refuses Bob direct access to Alice's task as well.
    const aliceTasks = await request.get('/api/tasks', {
      headers: { Authorization: `Bearer ${alice.token}` },
    })
    const { items } = (await aliceTasks.json()) as { items: { id: string }[] }
    const stolen = await request.get(`/api/tasks/${items[0].id}`, {
      headers: { Authorization: `Bearer ${bob.token}` },
    })
    expect(stolen.status()).toBe(404)
  })
})
