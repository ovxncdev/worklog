import { expect, test } from '@playwright/test'

import {
  createAccount,
  createTaskThroughUi,
  createTasks,
  openCreateTask,
  signIn,
  taskRow,
} from './helpers'

test.describe('tasks', () => {
  test('a created task is stored in the database and survives a reload', async ({
    page,
    request,
  }) => {
    const account = await createAccount(request)
    await signIn(page, account)
    await page.goto('/tasks')
    await expect(page.getByText('No tasks yet.')).toBeVisible()

    await createTaskThroughUi(page, {
      title: 'Write the project report',
      description: 'Methodology and results.',
      priority: 'high',
    })

    const row = taskRow(page, 'Write the project report')
    await expect(row).toContainText('To do')
    await expect(row).toContainText('High')
    await expect(page.getByText('Showing 1 to 1 of 1 tasks')).toBeVisible()

    await page.reload()
    await expect(taskRow(page, 'Write the project report')).toBeVisible()

    // And the server holds it, independently of this browser.
    const list = await request.get('/api/tasks', {
      headers: { Authorization: `Bearer ${account.token}` },
    })
    const body = (await list.json()) as { items: { title: string; description: string }[] }
    expect(body.items).toHaveLength(1)
    expect(body.items[0]).toMatchObject({
      title: 'Write the project report',
      description: 'Methodology and results.',
    })
  })

  test('the form requires a title', async ({ page, request }) => {
    const account = await createAccount(request)
    await signIn(page, account)
    await page.goto('/tasks')

    const dialog = await openCreateTask(page)
    await dialog.getByRole('button', { name: 'Create task' }).click()

    await expect(dialog.getByText('Enter a task title.')).toBeVisible()
    await expect(dialog).toBeVisible()
  })

  test('editing, completing and reopening a task', async ({ page, request }) => {
    const account = await createAccount(request)
    await createTasks(request, account, [{ title: 'Draft outline' }])
    await signIn(page, account)
    await page.goto('/tasks')

    const edit = async (change: (dialog: ReturnType<typeof page.locator>) => Promise<void>, title: string) => {
      await taskRow(page, title).getByRole('button', { name: /^Actions for/ }).click()
      await taskRow(page, title).getByRole('button', { name: 'Edit' }).click()
      const dialog = page.locator('.modal.show')
      await expect(dialog.getByText('Edit task')).toBeVisible()
      await change(dialog)
      await dialog.getByRole('button', { name: 'Save changes' }).click()
      await expect(page.locator('.modal.show')).toHaveCount(0)
    }

    // Rename and complete.
    await edit(async (dialog) => {
      await dialog.getByLabel('Task title').fill('Final outline')
      await dialog.getByLabel('Status').selectOption('done')
    }, 'Draft outline')

    const row = taskRow(page, 'Final outline')
    await expect(row).toContainText('Done')
    // Created and Completed columns both hold a date now: no dash left.
    await expect(row.locator('td').nth(4)).not.toHaveText('—')

    // The change is on the server.
    await page.reload()
    await expect(taskRow(page, 'Final outline')).toContainText('Done')

    // Reopen: the completion date is cleared again.
    await edit(async (dialog) => {
      await dialog.getByLabel('Status').selectOption('in-progress')
    }, 'Final outline')
    await expect(taskRow(page, 'Final outline')).toContainText('In progress')
    await expect(taskRow(page, 'Final outline').locator('td').nth(4)).toHaveText('—')
  })

  test('deleting asks for confirmation and removes the task for good', async ({
    page,
    request,
  }) => {
    const account = await createAccount(request)
    await createTasks(request, account, [{ title: 'Keep me' }, { title: 'Remove me' }])
    await signIn(page, account)
    await page.goto('/tasks')

    const openDelete = async () => {
      await taskRow(page, 'Remove me').getByRole('button', { name: /^Actions for/ }).click()
      await taskRow(page, 'Remove me').getByRole('button', { name: 'Delete' }).click()
      return page.locator('.modal.show')
    }

    // Cancelling changes nothing.
    await (await openDelete()).getByRole('button', { name: 'Cancel' }).click()
    await expect(page.locator('.modal.show')).toHaveCount(0)
    await expect(taskRow(page, 'Remove me')).toBeVisible()

    await (await openDelete()).getByRole('button', { name: 'Delete task' }).click()
    await expect(page.locator('.modal.show')).toHaveCount(0)
    await expect(taskRow(page, 'Remove me')).toHaveCount(0)
    await expect(page.getByText('Showing 1 to 1 of 1 tasks')).toBeVisible()

    await page.reload()
    await expect(taskRow(page, 'Keep me')).toBeVisible()
    await expect(taskRow(page, 'Remove me')).toHaveCount(0)
  })

  test('search, filters and sorting are answered by the server', async ({
    page,
    request,
  }) => {
    const account = await createAccount(request)
    await createTasks(request, account, [
      { title: 'Banana bread recipe', status: 'todo', priority: 'low' },
      { title: 'Annual report', status: 'in-progress', priority: 'high' },
      { title: 'Cherry picking guide', status: 'done', priority: 'medium' },
      { title: 'Quarterly REPORT', status: 'done', priority: 'high' },
    ])
    await signIn(page, account)
    await page.goto('/tasks')
    const titles = () => page.locator('tbody tr td:first-child')

    // Default: newest first.
    await expect(titles()).toHaveText([
      'Quarterly REPORT',
      'Cherry picking guide',
      'Annual report',
      'Banana bread recipe',
    ])

    // Search is case-insensitive and sent to the API.
    const searched = page.waitForRequest((r) => r.url().includes('search=report'))
    await page.getByLabel('Search tasks by title').fill('report')
    await searched
    await expect(titles()).toHaveText(['Quarterly REPORT', 'Annual report'])
    await expect(page.getByText('Showing 1 to 2 of 2 tasks')).toBeVisible()

    // Add a status filter on top of the search.
    await page.getByLabel('Filter by status').selectOption('done')
    await expect(titles()).toHaveText(['Quarterly REPORT'])

    // Nothing matches.
    await page.getByLabel('Filter by priority').selectOption('low')
    await expect(page.getByText('No tasks match the current search and filters.')).toBeVisible()

    // Clear everything, then sort by title.
    await page.getByLabel('Search tasks by title').fill('')
    await page.getByLabel('Filter by status').selectOption('all')
    await page.getByLabel('Filter by priority').selectOption('all')
    await page.getByRole('button', { name: 'Task title' }).click()
    await expect(titles()).toHaveText([
      'Annual report',
      'Banana bread recipe',
      'Cherry picking guide',
      'Quarterly REPORT',
    ])

    // Priority sorts low, medium, high: not alphabetically.
    await page.getByRole('button', { name: 'Priority' }).click()
    await expect(page.locator('tbody tr td:nth-child(3)')).toHaveText([
      'Low',
      'Medium',
      'High',
      'High',
    ])
  })

  test('pagination walks through every task exactly once', async ({ page, request }) => {
    const account = await createAccount(request)
    const tasks = Array.from({ length: 12 }, (_, index) => ({
      title: `Task ${String(index + 1).padStart(2, '0')}`,
    }))
    await createTasks(request, account, tasks)
    await signIn(page, account)
    await page.goto('/tasks')

    await expect(page.locator('tbody tr')).toHaveCount(10)
    await expect(page.getByText('Showing 1 to 10 of 12 tasks')).toBeVisible()
    await expect(page.locator('tbody tr td:first-child').first()).toHaveText('Task 12')

    await page.getByRole('button', { name: 'Next page' }).click()

    await expect(page.locator('tbody tr td:first-child')).toHaveText(['Task 02', 'Task 01'])
    await expect(page.getByText('Showing 11 to 12 of 12 tasks')).toBeVisible()
    await expect(page.getByRole('button', { name: 'Next page' })).toBeDisabled()
  })
})
