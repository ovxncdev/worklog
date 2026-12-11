/*
 * The data pages against a stubbed backend: what they request, and how
 * they show loading, data, empty and error states.
 */
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { jsonResponse, stubFetch } from '../test/http'
import type { RecordedRequest } from '../test/http'
import { TEST_SESSION, fakeAuthService, renderApp } from '../test/renderApp'

// ApexCharts needs a real layout engine. The charts are stood in for by a
// marker element; everything around them is the real page.
vi.mock('react-apexcharts/core', () => ({
  default: ({ type }: { type: string }) => <div data-testid={`chart-${type}`} />,
}))

afterEach(() => vi.unstubAllGlobals())

const signedIn = () => fakeAuthService({ restoreSession: async () => TEST_SESSION })

const task = (number: number, overrides: object = {}) => ({
  id: `00000000-0000-0000-0000-00000000000${number}`,
  title: `Task ${number}`,
  description: null,
  status: 'todo',
  priority: 'medium',
  created_at: '2026-12-07T15:00:00Z',
  updated_at: '2026-12-07T15:00:00Z',
  completed_at: null,
  ...overrides,
})

const page = (items: object[], total = items.length) => ({
  items,
  total,
  page: 1,
  page_size: 10,
  pages: Math.ceil(total / 10),
})

const stats = {
  total_tasks: 24,
  completed_tasks: 13,
  pending_tasks: 11,
  average_completion_seconds: 285_120,
  status_distribution: [
    { status: 'todo', count: 7 },
    { status: 'in-progress', count: 4 },
    { status: 'done', count: 13 },
  ],
}

const analytics = (days: number, completed = 3, created = 6) => ({
  timezone: 'UTC',
  days,
  start_date: '2026-12-01',
  end_date: '2026-12-07',
  completions: [{ date: '2026-12-07', count: completed }],
  completed_count: completed,
  created_count: created,
  status_distribution: stats.status_distribution,
  priority_distribution: [
    { priority: 'high', count: 2, percent: 33.3 },
    { priority: 'medium', count: 3, percent: 50 },
    { priority: 'low', count: 1, percent: 16.7 },
  ],
})

const forecast = {
  timezone: 'UTC',
  method: 'weekday_average',
  history_days: 35,
  min_history_days: 7,
  max_history_days: 56,
  history: [{ date: '2026-12-06', count: 2 }],
  today: { date: '2026-12-07', count: 1 },
  predictions: [
    { date: '2026-12-08', weekday: 'Tuesday', predicted: 0.8 },
    { date: '2026-12-09', weekday: 'Wednesday', predicted: 0.25 },
  ],
  predicted_total: 2.53,
  daily_average: 0.36,
}

type Route = (request: RecordedRequest, url: URL) => Response | undefined

/** A backend built from route handlers; unhandled requests fail the test. */
function backend(...routes: Route[]) {
  return stubFetch((request) => {
    const url = new URL(request.url, 'http://localhost')
    for (const route of routes) {
      const response = route(request, url)
      if (response) return response
    }
    throw new Error(`Unexpected request: ${request.method} ${request.url}`)
  })
}

const get =
  (path: string, respond: (url: URL) => Response): Route =>
  (request, url) =>
    request.method === 'GET' && url.pathname === path ? respond(url) : undefined

describe('Overview', () => {
  it('shows the statistics from the API, with the average converted from seconds', async () => {
    backend(
      get('/api/stats', () => jsonResponse(stats)),
      get('/api/analytics', () => jsonResponse(analytics(30))),
      get('/api/tasks', () => jsonResponse(page([task(1)]))),
    )

    renderApp('/', signedIn())

    const card = (label: string) =>
      screen.getByText(label).closest('.card') as HTMLElement
    await waitFor(() => expect(card('Total tasks')).toHaveTextContent('24'))
    expect(card('Completed tasks')).toHaveTextContent('13')
    expect(card('Pending tasks')).toHaveTextContent('11')
    // 285,120 seconds. Read as milliseconds this would say "5 min".
    expect(card('Average completion time')).toHaveTextContent('3.3 days')
    expect(await screen.findByText('Task 1')).toBeInTheDocument()
  })

  it('asks for 30 days of analytics and the five most recent tasks', async () => {
    const requests = backend(
      get('/api/stats', () => jsonResponse(stats)),
      get('/api/analytics', () => jsonResponse(analytics(30))),
      get('/api/tasks', () => jsonResponse(page([]))),
    )

    renderApp('/', signedIn())
    await screen.findByText('24')

    const urls = requests.map((r) => new URL(r.url, 'http://localhost'))
    const analyticsUrl = urls.find((u) => u.pathname === '/api/analytics')!
    const tasksUrl = urls.find((u) => u.pathname === '/api/tasks')!
    expect(analyticsUrl.searchParams.get('days')).toBe('30')
    expect(analyticsUrl.searchParams.get('tz')).toBeTruthy()
    expect(Object.fromEntries(tasksUrl.searchParams)).toEqual({
      sort: 'created_at',
      order: 'desc',
      page: '1',
      page_size: '5',
    })
  })

  it('shows a dash, not zero, when there is no average yet', async () => {
    backend(
      get('/api/stats', () =>
        jsonResponse({ ...stats, average_completion_seconds: null }),
      ),
      get('/api/analytics', () => jsonResponse(analytics(30))),
      get('/api/tasks', () => jsonResponse(page([]))),
    )

    renderApp('/', signedIn())

    const card = () =>
      screen.getByText('Average completion time').closest('.card') as HTMLElement
    await waitFor(() => expect(card()).toHaveTextContent('—'))
  })

  it('shows an error with a retry when the statistics fail, and recovers', async () => {
    let attempts = 0
    backend(
      get('/api/stats', () => {
        attempts += 1
        return attempts === 1
          ? jsonResponse({ detail: 'Internal server error.' }, 500)
          : jsonResponse(stats)
      }),
      get('/api/analytics', () => jsonResponse(analytics(30))),
      get('/api/tasks', () => jsonResponse(page([]))),
    )

    renderApp('/', signedIn())

    const alert = await screen.findByText(/statistics could not be loaded/i)
    await userEvent.click(
      within(alert.closest('.alert') as HTMLElement).getByRole('button', {
        name: 'Try again',
      }),
    )

    expect(await screen.findByText('24')).toBeInTheDocument()
    expect(screen.queryByText(/statistics could not be loaded/i)).not.toBeInTheDocument()
  })
})

describe('Tasks', () => {
  it('lists the tasks returned by the API', async () => {
    backend(
      get('/api/tasks', () =>
        jsonResponse(
          page([
            task(1, { status: 'in-progress', priority: 'high' }),
            task(2, { status: 'done', completed_at: '2026-12-07T16:00:00Z' }),
          ]),
        ),
      ),
    )

    renderApp('/tasks', signedIn())

    const first = (await screen.findByText('Task 1')).closest('tr') as HTMLElement
    expect(first).toHaveTextContent('In progress')
    expect(first).toHaveTextContent('High')
    expect(screen.getByText('Showing 1 to 2 of 2 tasks')).toBeInTheDocument()
  })

  it('shows a loading state, then an empty state for a user with no tasks', async () => {
    backend(get('/api/tasks', () => jsonResponse(page([]))))

    renderApp('/tasks', signedIn())

    expect(await screen.findByText('Loading tasks…')).toBeInTheDocument()
    expect(await screen.findByText(/No tasks yet\./)).toBeInTheDocument()
    expect(screen.getByText('Showing 0 to 0 of 0 tasks')).toBeInTheDocument()
  })

  it('shows an error with a retry when the list fails, and recovers', async () => {
    let attempts = 0
    backend(
      get('/api/tasks', () => {
        attempts += 1
        return attempts === 1
          ? jsonResponse({ detail: 'Internal server error.' }, 500)
          : jsonResponse(page([task(1)]))
      }),
    )

    renderApp('/tasks', signedIn())

    expect(await screen.findByText('The tasks could not be loaded.')).toBeInTheDocument()
    expect(screen.getByText('The server had a problem. Try again shortly.')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))

    expect(await screen.findByText('Task 1')).toBeInTheDocument()
  })

  it('sends search, filters and sorting to the server', async () => {
    const requests = backend(get('/api/tasks', () => jsonResponse(page([task(1)]))))
    const user = userEvent.setup()
    renderApp('/tasks', signedIn())
    await screen.findByText('Task 1')

    await user.type(screen.getByLabelText('Search tasks by title'), 'report')
    await user.selectOptions(screen.getByLabelText('Filter by status'), 'in-progress')
    await user.selectOptions(screen.getByLabelText('Filter by priority'), 'high')
    await user.click(screen.getByRole('button', { name: 'Task title' }))

    await waitFor(() => {
      const last = new URL(requests.at(-1)!.url, 'http://localhost')
      expect(Object.fromEntries(last.searchParams)).toEqual({
        search: 'report',
        status: 'in-progress',
        priority: 'high',
        sort: 'title',
        order: 'asc',
        page: '1',
        page_size: '10',
      })
    })
  })

  it('waits for typing to pause instead of searching on every keystroke', async () => {
    const requests = backend(get('/api/tasks', () => jsonResponse(page([task(1)]))))
    renderApp('/tasks', signedIn())
    await screen.findByText('Task 1')
    const before = requests.length

    await userEvent.type(screen.getByLabelText('Search tasks by title'), 'report')
    await waitFor(() =>
      expect(requests.at(-1)!.url).toContain('search=report'),
    )

    const searches = requests.slice(before).map((r) => r.url)
    expect(searches.some((url) => /search=r(&|$)/.test(url))).toBe(false)
    expect(searches.length).toBeLessThan('report'.length)
  })

  it('says so when a search or filter matches nothing', async () => {
    backend(
      get('/api/tasks', (url) =>
        jsonResponse(page(url.searchParams.has('status') ? [] : [task(1)])),
      ),
    )
    renderApp('/tasks', signedIn())
    await screen.findByText('Task 1')

    await userEvent.selectOptions(screen.getByLabelText('Filter by status'), 'done')

    expect(
      await screen.findByText('No tasks match the current search and filters.'),
    ).toBeInTheDocument()
  })
})

describe('Task changes', () => {
  const post = (respond: (request: RecordedRequest) => Response): Route => (request, url) =>
    request.method === 'POST' && url.pathname === '/api/tasks' ? respond(request) : undefined

  async function openCreateForm() {
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Create task' }))
    // Both modals are always in the document; find the one with the form.
    const dialog = document.querySelector('#task-title')!.closest('.modal') as HTMLElement
    await waitFor(() => expect(dialog).toHaveClass('show'))
    return { user, dialog }
  }

  it('creates through the API, then reloads the list from the server', async () => {
    const saved: object[] = []
    const requests = backend(
      post((request) => {
        saved.push(task(9, request.body as object))
        return jsonResponse(saved[0], 201)
      }),
      get('/api/tasks', () => jsonResponse(page(saved))),
    )
    renderApp('/tasks', signedIn())
    await screen.findByText(/No tasks yet\./)

    const { user, dialog } = await openCreateForm()
    await user.type(within(dialog).getByLabelText(/Task title/), 'Write the report')
    await user.selectOptions(within(dialog).getByLabelText('Status'), 'in-progress')
    await user.click(within(dialog).getByRole('button', { name: 'Create task', hidden: true }))

    // The row appears because the list was fetched again, not patched locally.
    const row = (await screen.findByText('Write the report', { selector: 'td' })).closest(
      'tr',
    ) as HTMLElement
    expect(row).toHaveTextContent('In progress')
    const sent = requests.find((r) => r.method === 'POST')!
    expect(sent.body).toEqual({
      title: 'Write the report',
      description: '',
      status: 'in-progress',
      priority: 'medium',
    })
    expect(requests.filter((r) => r.method === 'GET').length).toBeGreaterThan(1)
  })

  it('marks statistics, analytics and the forecast stale after a change', async () => {
    backend(
      post(() => jsonResponse(task(9), 201)),
      get('/api/tasks', () => jsonResponse(page([]))),
    )
    const { queryClient } = renderApp('/tasks', signedIn())
    await screen.findByText(/No tasks yet\./)
    queryClient.setQueryData(['stats'], { cached: true })
    queryClient.setQueryData(['analytics', 30, 'UTC'], { cached: true })
    queryClient.setQueryData(['forecast', 'UTC'], { cached: true })

    const { user, dialog } = await openCreateForm()
    await user.type(within(dialog).getByLabelText(/Task title/), 'Anything')
    await user.click(within(dialog).getByRole('button', { name: 'Create task', hidden: true }))

    await waitFor(() => {
      for (const key of [['stats'], ['analytics', 30, 'UTC'], ['forecast', 'UTC']]) {
        expect(queryClient.getQueryState(key)?.isInvalidated, key.join('/')).toBe(true)
      }
    })
  })

  it('keeps the form open and shows the reason when the server refuses', async () => {
    backend(
      post(() =>
        jsonResponse(
          {
            detail: [
              {
                loc: ['body', 'title'],
                type: 'string_too_long',
                msg: 'String should have at most 200 characters',
              },
            ],
          },
          422,
        ),
      ),
      get('/api/tasks', () => jsonResponse(page([]))),
    )
    renderApp('/tasks', signedIn())
    await screen.findByText(/No tasks yet\./)

    const { user, dialog } = await openCreateForm()
    await user.type(within(dialog).getByLabelText(/Task title/), 'Still here')
    await user.click(within(dialog).getByRole('button', { name: 'Create task', hidden: true }))

    expect(await within(dialog).findByRole('alert', { hidden: true })).toHaveTextContent(
      'String should have at most 200 characters',
    )
    expect(within(dialog).getByLabelText(/Task title/)).toHaveValue('Still here')
    expect(within(dialog).getByRole('button', { name: 'Create task', hidden: true })).toBeEnabled()
  })

  it('requires a title before sending anything', async () => {
    const requests = backend(get('/api/tasks', () => jsonResponse(page([]))))
    renderApp('/tasks', signedIn())
    await screen.findByText(/No tasks yet\./)

    const { user, dialog } = await openCreateForm()
    await user.click(within(dialog).getByRole('button', { name: 'Create task', hidden: true }))

    expect(within(dialog).getByText('Enter a task title.')).toBeInTheDocument()
    expect(requests.some((r) => r.method === 'POST')).toBe(false)
  })
})

describe('Analytics', () => {
  it('requests the chosen window and shows its counts', async () => {
    const requests = backend(
      get('/api/analytics', (url) => {
        const days = Number(url.searchParams.get('days'))
        return jsonResponse(days === 7 ? analytics(7, 1, 2) : analytics(days, 11, 20))
      }),
    )
    renderApp('/analytics', signedIn())

    expect(
      await screen.findByText('11 tasks completed in the last 30 days, by completion date'),
    ).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Last 7 days' }))

    expect(
      await screen.findByText('1 task completed in the last 7 days, by completion date'),
    ).toBeInTheDocument()
    expect(
      screen.getByText('2 tasks created in the last 7 days, by priority'),
    ).toBeInTheDocument()
    expect(requests.map((r) => new URL(r.url, 'http://x').searchParams.get('days'))).toEqual(
      ['30', '7'],
    )
  })

  it('shows an error with a retry in each card when the request fails', async () => {
    backend(get('/api/analytics', () => jsonResponse({ detail: 'x' }, 503)))

    renderApp('/analytics', signedIn())

    const errors = await screen.findAllByText('The analytics could not be loaded.')
    expect(errors).toHaveLength(3)
    expect(screen.getAllByRole('button', { name: 'Try again' })).toHaveLength(3)
  })
})

describe('Forecast', () => {
  it('displays the totals and predictions calculated by the backend', async () => {
    backend(get('/api/forecast', () => jsonResponse(forecast)))

    renderApp('/forecast', signedIn())

    const card = (label: string) =>
      screen.getByText(label).closest('.card') as HTMLElement
    await screen.findByText('Expected completions, next 2 days')
    expect(card('Expected completions, next 2 days')).toHaveTextContent('2.5')
    expect(card('Expected daily average')).toHaveTextContent('0.4')
    const rows = screen.getAllByRole('row').slice(1)
    expect(rows.map((row) => row.textContent)).toEqual([
      'Dec 8, 2026Tuesday0.8',
      'Dec 9, 2026Wednesday0.3',
    ])
    expect(screen.getByText(/Based on the last 35 days up to yesterday/)).toBeInTheDocument()
    expect(screen.getByText(/Today is left out/)).toBeInTheDocument()
  })

  it('explains the fallback method when the backend used it', async () => {
    backend(
      get('/api/forecast', () =>
        jsonResponse({ ...forecast, method: 'overall_average', history_days: 9 }),
      ),
    )

    renderApp('/forecast', signedIn())

    expect(
      await screen.findByText(/less than two weeks of history/),
    ).toBeInTheDocument()
  })

  it('shows the explicit "not enough history" state, using the backend\'s numbers', async () => {
    backend(
      get('/api/forecast', () =>
        jsonResponse({
          ...forecast,
          method: 'insufficient_history',
          history_days: 3,
          history: [],
          predictions: [],
          predicted_total: null,
          daily_average: null,
        }),
      ),
    )

    renderApp('/forecast', signedIn())

    expect(await screen.findByText('Not enough history to forecast')).toBeInTheDocument()
    expect(screen.getByText(/at least 7 days/)).toHaveTextContent('So far there are 3 days.')
    expect(screen.queryByText('Expected daily average')).not.toBeInTheDocument()
  })

  it('shows an error with a retry when the forecast fails', async () => {
    backend(get('/api/forecast', () => jsonResponse({ detail: 'x' }, 500)))

    renderApp('/forecast', signedIn())

    expect(await screen.findByText('The forecast could not be loaded.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })
})
