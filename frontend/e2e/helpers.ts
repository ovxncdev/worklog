import { randomUUID } from 'node:crypto'

import { expect } from '@playwright/test'
import type { APIRequestContext, Page } from '@playwright/test'

/*
 * Every test creates its own throwaway account, so tests never depend on
 * each other's data. The password is random per run; nothing here is a
 * real credential.
 */
export const PASSWORD = `e2e-${randomUUID()}`

export function uniqueEmail(): string {
  return `e2e-${randomUUID()}@example.com`
}

export interface Account {
  email: string
  password: string
  /** A valid access token, for preparing data through the API. */
  token: string
}

/** Registers an account and signs it in, both through the API. */
export async function createAccount(request: APIRequestContext): Promise<Account> {
  const credentials = { email: uniqueEmail(), password: PASSWORD }
  const registered = await request.post('/api/auth/register', { data: credentials })
  expect(registered.status()).toBe(201)
  const login = await request.post('/api/auth/login', { data: credentials })
  expect(login.status()).toBe(200)
  const { access_token } = (await login.json()) as { access_token: string }
  return { ...credentials, token: access_token }
}

export interface TaskInput {
  title: string
  status?: 'todo' | 'in-progress' | 'done'
  priority?: 'low' | 'medium' | 'high'
  description?: string
}

/** Creates tasks through the API, in order (so the last one is the newest). */
export async function createTasks(
  request: APIRequestContext,
  account: Account,
  tasks: TaskInput[],
): Promise<void> {
  for (const task of tasks) {
    const response = await request.post('/api/tasks', {
      data: task,
      headers: { Authorization: `Bearer ${account.token}` },
    })
    expect(response.status()).toBe(201)
  }
}

/** Signs in through the login form and waits for the application shell. */
export async function signIn(
  page: Page,
  account: Pick<Account, 'email' | 'password'>,
): Promise<void> {
  await page.goto('/login')
  await page.getByLabel('Email address').fill(account.email)
  await page.getByLabel('Password', { exact: true }).fill(account.password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible()
}

/** A link in the sidebar, by its exact label. */
export function navLink(page: Page, name: string) {
  return page.locator('.navbar-vertical').getByRole('link', { name, exact: true })
}

export async function signOut(page: Page): Promise<void> {
  await navLink(page, 'Settings').click()
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByText('Sign in to your account')).toBeVisible()
}

/** The value shown in one of the statistics cards. */
export function statCard(page: Page, label: string) {
  return page.locator('.card', { has: page.getByText(label, { exact: true }) }).locator('.h1')
}

/** Opens the "Create task" modal and returns its dialog. */
export async function openCreateTask(page: Page) {
  await page.getByRole('button', { name: 'Create task' }).first().click()
  const dialog = page.locator('.modal.show')
  await expect(dialog.getByText('Create task').first()).toBeVisible()
  return dialog
}

export async function createTaskThroughUi(page: Page, task: TaskInput): Promise<void> {
  const dialog = await openCreateTask(page)
  await dialog.getByLabel('Task title').fill(task.title)
  if (task.description) await dialog.getByLabel('Description').fill(task.description)
  if (task.status) await dialog.getByLabel('Status').selectOption(task.status)
  if (task.priority) await dialog.getByLabel('Priority').selectOption(task.priority)
  await dialog.getByRole('button', { name: 'Create task' }).click()
  await expect(page.locator('.modal.show')).toHaveCount(0)
}

/** The table row for a task, by its title. */
export function taskRow(page: Page, title: string) {
  return page.locator('tbody tr', { has: page.getByText(title, { exact: true }) })
}
